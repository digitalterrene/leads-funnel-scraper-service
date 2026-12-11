import asyncio
import ipaddress
import secrets
import socket
import time
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings

_bearer = HTTPBearer(auto_error=False)
_ALLOWED_PORTS = {None, 80, 443, 8080, 8443}
_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".home.arpa")
_BLOCKED_HOSTS = {"localhost", "metadata.google.internal", "169.254.169.254"}


class SsrfBlockedError(ValueError):
    """Raised when a target URL violates SSRF safety rules."""


def verify_bearer_token(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> None:
    expected = settings.scraper_api_token.strip()
    if not expected:
        # Local dev convenience when SCRAPER_API_TOKEN is intentionally blank
        return

    if not creds or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token.",
        )

    if not secrets.compare_digest(creds.credentials, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Bearer token.",
        )


def _is_disallowed_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True

    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(raw_url: str, *, resolve_dns: bool = True) -> str:
    """Validates that a URL is public HTTP(S) and does not point to internal/private IPs."""
    url = raw_url.strip()
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise SsrfBlockedError(f"Unsupported URL scheme: {parsed.scheme!r}")

    if parsed.username or parsed.password:
        raise SsrfBlockedError("URLs with embedded credentials are not allowed.")

    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise SsrfBlockedError("URL is missing a hostname.")

    if host in _BLOCKED_HOSTS or any(host.endswith(s) for s in _BLOCKED_HOST_SUFFIXES):
        raise SsrfBlockedError(f"Blocked internal hostname: {host}")

    if parsed.port not in _ALLOWED_PORTS:
        raise SsrfBlockedError(f"Blocked non-standard port: {parsed.port}")

    # Direct IP literal check
    is_ip_literal = False
    try:
        ipaddress.ip_address(host)
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False

    if is_ip_literal:
        if _is_disallowed_ip(host):
            raise SsrfBlockedError(f"Blocked non-public IP address: {host}")
        return url

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror as exc:
            raise SsrfBlockedError(f"Could not resolve hostname {host}: {exc}") from exc

        for info in infos:
            sockaddr = info[4]
            if sockaddr and _is_disallowed_ip(sockaddr[0]):
                raise SsrfBlockedError(
                    f"Hostname {host} resolves to a non-public IP address."
                )

    return url


class DomainRateLimiter:
    """Polite per-domain rate limiter so we never hammer a single business site."""

    def __init__(self, min_interval_sec: float = 1.0) -> None:
        self._min_interval = max(0.0, min_interval_sec)
        self._last_seen: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def wait_turn(self, host: str) -> None:
        if self._min_interval <= 0:
            return
        key = host.lower().strip()
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            prev = self._last_seen.get(key, 0.0)
            wait = self._min_interval - (now - prev)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_seen[key] = time.monotonic()
