# Runbook: Coolify Deployment & Verification

This runbook covers deploying, configuring, verifying, and rolling back **AuthenticProfile Scraper Service** on Coolify.

---

## 1. Prerequisites
- Standalone GitHub repository created from `authenticprofile-scraper-service`.
- Coolify server with Docker and HTTPS reverse proxy (Traefik/Caddy) configured.
- Strong random Bearer token generated:
  ```bash
  openssl rand -hex 32
  ```

---

## 2. Coolify Resource Setup
1. In Coolify, select **+ New Resource → Public/Private Repository**.
2. Point to your `authenticprofile-scraper-service` GitHub repo (branch `main`).
3. Choose **Build Pack: Dockerfile** (or **Docker Compose** using `docker-compose.yml`).
4. Set **Port Exposes** to `8000` and assign your domain (e.g. `https://scraper.authenticprofile.com`).
5. Configure **Environment Variables** in Coolify:

| Variable | Recommended Value | Notes |
| :--- | :--- | :--- |
| `SCRAPER_API_TOKEN` | `<64-char-hex-secret>` | Must match `SCRAPER_API_TOKEN` in Vercel/Next.js. |
| `RESPECT_ROBOTS_TXT` | `true` | Honors site `robots.txt` directives. |
| `ENABLE_JS_RENDER` | `false` | Keep `false` unless `INSTALL_BROWSER=true` build arg is set. |
| `DEFAULT_TIMEOUT_MS` | `15000` | Per-request upstream timeout (ms). |
| `PER_DOMAIN_MIN_INTERVAL_SEC` | `1.0` | Minimum delay between requests to the same host. |
| `CACHE_TTL_SECONDS` | `600` | In-memory fetched page cache TTL (10 minutes). |
| `MAX_CONCURRENT_FETCHES` | `8` | Global concurrency cap. |
| `LOG_LEVEL` | `info` | Structured uvicorn/app log verbosity. |

6. **Optional JS Rendering (Playwright/Chromium):**
   - Only enable if target sites require JS rendering.
   - Add Docker build arg `INSTALL_BROWSER=true`, set `ENABLE_JS_RENDER=true`, and raise container memory limit in Coolify to at least `2G`.
7. Set **Healthcheck** path to `/health`, port `8000`, interval `30s`.

---

## 3. Post-Deploy Smoke Verification

Run these three checks from your workstation after Coolify marks the container healthy:

```bash
# 1. Healthcheck (must return 200 without auth)
curl -fsS https://scraper.authenticprofile.com/health

# 2. Auth gate (must return 401 without Bearer token)
curl -i -X POST https://scraper.authenticprofile.com/fetch \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.com"}'

# 3. Authenticated /fetch smoke test (must return 200 with markdown)
curl -fsS -X POST https://scraper.authenticprofile.com/fetch \
  -H "Authorization: Bearer $SCRAPER_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.com","renderJs":false}'
```

---

## 4. Wiring to AuthenticProfile Next.js (Vercel)
Add these two variables to your Vercel project (Production & Preview) and redeploy:
```env
SCRAPER_BASE_URL=https://scraper.authenticprofile.com
SCRAPER_API_TOKEN=<same-secret-as-coolify>
```
`getScraperClient()` in Next.js will automatically switch from `MockScraperClient` to `HttpScraperClient`.

---

## 5. Rollback Procedure
- **Instant Next.js Fallback:** Set `SCRAPER_USE_MOCK=true` (or unset `SCRAPER_BASE_URL`) in Vercel to immediately isolate Next.js from scraper outages without redeploying the Python service.
- **Coolify Container Rollback:** In Coolify → **Deployments**, click **Rollback** on the previous healthy image SHA.
