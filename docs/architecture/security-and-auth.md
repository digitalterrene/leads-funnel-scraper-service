# Security & Authentication Architecture

Because this microservice performs outbound HTTP requests based on caller-supplied URLs, security controls are enforced at every layer.

---

## 1. Service-to-Service Authentication
- Controlled by `SCRAPER_API_TOKEN` in the Coolify environment.
- Verified via `verify_bearer_token` (`app/security.py`) using `secrets.compare_digest` to prevent timing attacks.
- Never expose this service to browser clients directly; only the AuthenticProfile Next.js backend (`HttpScraperClient`) should hold `SCRAPER_API_TOKEN`.

## 2. SSRF Protection (`validate_public_url`)
Every URL is validated **before** making any network request and **again** on the resolved `finalUrl` after redirects:
- **Allowed schemes:** `http`, `https` only (`file://`, `ftp://`, `gopher://` rejected).
- **Allowed ports:** `80`, `443`, `8080`, `8443` only.
- **Blocked hostnames:** `localhost`, `metadata.google.internal`, `169.254.169.254`, and any `*.local`, `*.internal`, `*.localhost`, `*.home.arpa` suffix.
- **Blocked IP ranges (both literals and DNS resolution):** private (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `fc00::/7`), loopback (`127.0.0.0/8`, `::1`), link-local (`169.254.0.0/16`, `fe80::/10`), multicast, reserved, and unspecified.
- **Embedded credentials:** URLs containing `user:pass@` are blocked.

## 3. Polite Crawling Controls
- **`robots.txt` (`app/robots.py`):** Enabled by default (`RESPECT_ROBOTS_TXT=true`), cached for 30 minutes per origin. Disallowed paths return `status: 403` without fetching the target page.
- **Per-Domain Rate Limiter (`DomainRateLimiter`):** Enforces `PER_DOMAIN_MIN_INTERVAL_SEC` (default `1.0s`) between requests to the same hostname.
- **Concurrency Cap:** `asyncio.Semaphore(MAX_CONCURRENT_FETCHES)` (default `8`) protects container CPU and memory.

## 4. Container Hardening
- `Dockerfile` creates and switches to an unprivileged `appuser` before launching `uvicorn`.
- `docker-compose.yml` caps container memory at `1G` and configures a `/health` check every 30s.
