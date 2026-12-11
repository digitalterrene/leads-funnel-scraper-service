import asyncio
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from markdownify import markdownify as html_to_markdown

from app.config import Settings
from app.robots import RobotsChecker
from app.security import DomainRateLimiter, SsrfBlockedError, validate_public_url

logger = logging.getLogger(__name__)

# Optional Scrapling import (preferred HTTP/stealth engine)
try:
    from scrapling.fetchers import Fetcher as ScraplingFetcher  # type: ignore

    SCRAPLING_AVAILABLE = True
except Exception:
    ScraplingFetcher = None
    SCRAPLING_AVAILABLE = False

try:
    from scrapling.fetchers import StealthyFetcher as ScraplingStealthyFetcher  # type: ignore
except Exception:
    ScraplingStealthyFetcher = None


@dataclass
class FetchedPage:
    final_url: str
    status: int
    html: str
    markdown: str
    links: list[str]
    fetched_at: str
    error: str | None = None


def clean_html_to_markdown(html: str, base_url: str, max_chars: int = 120_000) -> tuple[str, list[str]]:
    """Strips boilerplate tags, converts to clean Markdown, and extracts normalized links."""
    soup = BeautifulSoup(html, "lxml")

    # Collect links before stripping layout elements (footer often holds /contact)
    seen_links: set[str] = set()
    links: list[str] = []
    for a in soup.find_all("a", href=True):
        href = str(a.get("href", "")).strip()
        if not href or href.startswith(("#", "javascript:")):
            continue
        if href.startswith(("mailto:", "tel:")):
            resolved = href
        else:
            resolved = urljoin(base_url, href)
            parsed = urlparse(resolved)
            if parsed.scheme not in ("http", "https"):
                continue
        if resolved not in seen_links:
            seen_links.add(resolved)
            links.append(resolved)
            if len(links) >= 300:
                break

    # Remove non-content elements
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "template"]):
        tag.decompose()

    md = html_to_markdown(str(soup), heading_style="ATX", strip=["img"])
    md = re.sub(r"\n{3,}", "\n\n", md)
    md = re.sub(r"[ \t]{2,}", " ", md).strip()
    if len(md) > max_chars:
        md = md[:max_chars]

    return md, links


class PageFetcher:
    """Scrapling-powered HTTP/JS page fetcher with SSRF protection, robots.txt, rate limiting, and TTL cache."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._robots = RobotsChecker(settings.user_agent)
        self._limiter = DomainRateLimiter(settings.per_domain_min_interval_sec)
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_fetches)
        self._cache: dict[str, tuple[float, FetchedPage]] = {}

    def _get_cached(self, key: str) -> FetchedPage | None:
        entry = self._cache.get(key)
        if not entry:
            return None
        if time.monotonic() - entry[0] > self._settings.cache_ttl_seconds:
            self._cache.pop(key, None)
            return None
        return entry[1]

    def _set_cached(self, key: str, page: FetchedPage) -> None:
        # Keep cache bounded
        if len(self._cache) > 500:
            oldest_key = next(iter(self._cache))
            self._cache.pop(oldest_key, None)
        self._cache[key] = (time.monotonic(), page)

    async def _fetch_raw_scrapling(
        self, url: str, timeout_sec: float, render_js: bool
    ) -> tuple[str, int, str]:
        """Runs Scrapling Fetcher (or StealthyFetcher when JS rendering is enabled) in a worker thread."""

        def _sync_fetch() -> tuple[str, int, str]:
            if render_js and self._settings.enable_js_render and ScraplingStealthyFetcher is not None:
                resp = ScraplingStealthyFetcher.fetch(
                    url,
                    headless=True,
                    network_idle=True,
                    timeout=int(timeout_sec * 1000),
                )
            elif ScraplingFetcher is not None:
                resp = ScraplingFetcher.get(
                    url,
                    timeout=timeout_sec,
                    follow_redirects=True,
                    stealthy_headers=True,
                )
            else:
                raise RuntimeError("Scrapling not available")

            status_code = int(getattr(resp, "status", 200) or 200)
            final_url = str(getattr(resp, "url", url) or url)
            body = getattr(resp, "html_content", None)
            if not body:
                raw_body = getattr(resp, "body", b"")
                body = raw_body.decode("utf-8", errors="replace") if isinstance(raw_body, (bytes, bytearray)) else str(raw_body)
            return final_url, status_code, body

        return await asyncio.to_thread(_sync_fetch)

    async def _fetch_raw_httpx(self, url: str, timeout_sec: float) -> tuple[str, int, str]:
        async with httpx.AsyncClient(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={
                "User-Agent": self._settings.user_agent,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-ZA,en;q=0.9",
            },
        ) as client:
            resp = await client.get(url)
            return str(resp.url), resp.status_code, resp.text

    async def fetch(
        self,
        url: str,
        *,
        render_js: bool = False,
        timeout_ms: int | None = None,
        skip_cache: bool = False,
    ) -> FetchedPage:
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            validated_url = validate_public_url(url)
        except SsrfBlockedError as exc:
            return FetchedPage(
                final_url=url,
                status=400,
                html="",
                markdown="",
                links=[],
                fetched_at=now_iso,
                error=f"SSRF check blocked URL: {exc}",
            )

        cache_key = f"{validated_url}::js={int(render_js)}"
        if not skip_cache:
            cached = self._get_cached(cache_key)
            if cached is not None:
                return cached

        if self._settings.respect_robots_txt:
            allowed = await self._robots.is_allowed(validated_url)
            if not allowed:
                return FetchedPage(
                    final_url=validated_url,
                    status=403,
                    html="",
                    markdown="",
                    links=[],
                    fetched_at=now_iso,
                    error="Disallowed by site robots.txt",
                )

        host = urlparse(validated_url).hostname or ""
        timeout_sec = max(1.0, min(30.0, (timeout_ms or self._settings.default_timeout_ms) / 1000.0))

        async with self._semaphore:
            await self._limiter.wait_turn(host)
            try:
                if SCRAPLING_AVAILABLE:
                    try:
                        final_url, status_code, html = await self._fetch_raw_scrapling(
                            validated_url, timeout_sec, render_js
                        )
                    except Exception as scrapling_err:
                        logger.warning(
                            "Scrapling fetch failed for %s (%s); falling back to httpx",
                            validated_url,
                            scrapling_err,
                        )
                        final_url, status_code, html = await self._fetch_raw_httpx(
                            validated_url, timeout_sec
                        )
                else:
                    final_url, status_code, html = await self._fetch_raw_httpx(
                        validated_url, timeout_sec
                    )
            except Exception as exc:
                return FetchedPage(
                    final_url=validated_url,
                    status=504,
                    html="",
                    markdown="",
                    links=[],
                    fetched_at=datetime.now(timezone.utc).isoformat(),
                    error=f"Fetch error: {exc}",
                )

        # Re-validate redirect target against SSRF
        try:
            validate_public_url(final_url, resolve_dns=False)
        except SsrfBlockedError as exc:
            return FetchedPage(
                final_url=validated_url,
                status=403,
                html="",
                markdown="",
                links=[],
                fetched_at=datetime.now(timezone.utc).isoformat(),
                error=f"Redirect target blocked by SSRF guard: {exc}",
            )

        markdown, links = clean_html_to_markdown(
            html, final_url, max_chars=self._settings.max_markdown_chars
        )
        page = FetchedPage(
            final_url=final_url,
            status=status_code,
            html=html,
            markdown=markdown,
            links=links,
            fetched_at=datetime.now(timezone.utc).isoformat(),
            error=None if 200 <= status_code < 400 else f"HTTP {status_code}",
        )
        if 200 <= status_code < 400:
            self._set_cached(cache_key, page)
        return page
