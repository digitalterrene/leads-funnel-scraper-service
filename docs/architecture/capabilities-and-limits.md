# Capabilities, Supported Tasks & Production Limits

This document defines **what the AuthenticProfile Scraper Service is designed to handle** (with concrete request/response examples), **what it intentionally will not do**, and its **production readiness & scaling boundaries** on Coolify.

---

## 1. Supported Tasks (With Examples)

### 1. Public Website Fetch & Clean Markdown (`POST /fetch`)
Fetches a public business website (WordPress, static HTML, Next.js/SSR, Wix SSR, Shopify) via Scrapling, strips `<script>`/`<style>`/`<svg>` clutter, and returns clean Markdown + normalized links.

**Example — Static / WordPress SA Business Site:**
```json
{
  "url": "https://centurionsolar.co.za",
  "renderJs": false,
  "timeoutMs": 15000
}
```
- **Typical latency:** `400ms – 1.5s` (or `<5ms` on 10-minute cache hit).
- **Output:** Clean Markdown (capped at `MAX_MARKDOWN_CHARS`, default `120,000`) and up to `300` normalized `http(s)`/`mailto:`/`tel:` links.

**Example — Client-Rendered SPA (Optional JS Rendering):**
```json
{
  "url": "https://some-react-spa.co.za",
  "renderJs": true,
  "timeoutMs": 25000
}
```
- **Requirement:** Container must be built with `--build-arg INSTALL_BROWSER=true`, `ENABLE_JS_RENDER=true`, and at least `2G` RAM in Coolify.

---

### 2. Multi-Page Contact Extraction (`POST /extract-contacts`)
Fetches the homepage and automatically discovers and probes up to `maxPages - 1` same-domain subpages matching `/contact`, `/contact-us`, `/about`, `/get-in-touch`, `/locations`, or `/team`.

**Example:**
```json
{
  "url": "https://hatfielddental.co.za",
  "maxPages": 4
}
```
- **Extracts with provenance (`source_url`, `found_via`, `snippet`, `confidence`):**
  - Emails (`mailto:`, JSON-LD `email`, visible-text regex) — filters junk (`noreply@`, `sentry.io`, `.png` assets) and tags role addresses (`info@`, `quotes@`, `bookings@`) as `subtype: "role"`.
  - South African phones (`tel:`, JSON-LD `telephone`, visible-text regex) — normalized to E.164 (`+27...`) via `phonenumbers` (region `ZA`) with `subtype`: `mobile`, `landline`, or `non_direct` (`0800`/`0860`/`0861`/`0862`).
  - Public social profiles (`facebook.com`, `instagram.com`, `linkedin.com`, `wa.me`, `x.com`, `tiktok.com`, `youtube.com`) from anchors and JSON-LD `sameAs`.

---

### 3. Universal Business & Service-Provider Directory Discovery (`POST /discover`)
Discovers businesses from **virtually any public business or service-provider directory** using a 3-strategy universal parser (`parse_generic_directory_html`):
1. **Schema.org JSON-LD** (`ItemList`, `LocalBusiness`, `Organization`, `Plumber`, `Service`, etc.)
2. **Schema.org HTML Microdata** (`itemscope` + `itemtype`)
3. **Structural repeating business card heuristics** (semantic `<article>`, `<li>`, `<tr>`, and class-hinted cards containing a title + at least one business signal such as phone, email, address, website, or social link — stripping `<nav>`/`<header>`/`<footer>` noise automatically)

**Example A — Any Custom Directory URL (Snupit, Brabys, chamber member lists, trade directories, etc.):**
```json
{
  "source": "directory",
  "directoryUrl": "https://www.snupit.co.za/pretoria/plumbers",
  "niche": "plumbers",
  "area": "Pretoria",
  "limit": 25
}
```

**Example B — Automatic Multi-Directory South Africa Discovery (Yellosa + Hotfrog ZA + Cylex ZA):**
```json
{
  "source": "directory",
  "niche": "plumbers",
  "area": "Centurion",
  "limit": 20
}
```
- **Safety behavior:** Honors SSRF guards and `robots.txt`, and logs a loud warning if 0 listings are extracted.

---

### 4. Async Background Jobs (`asyncJob: true` + `GET /jobs/{jobId}`)
For slower multi-page or JS-rendered jobs that might exceed a caller's single-request timeout, any `POST` endpoint accepts `"asyncJob": true` and returns `{ "jobId": "job_...", "status": "queued" }`, which `HttpScraperClient` polls via `GET /jobs/{jobId}`.

---

## 2. What This Service Intentionally CANNOT / Will NOT Do

| Out-of-Scope Task | Reason |
| :--- | :--- |
| **Bypass CAPTCHAs, Cloudflare Turnstile, or WAF blocks** | Hard policy non-goal. If a site gates access behind a challenge, the service returns the upstream status/error cleanly. |
| **Log into authenticated portals** (LinkedIn, Facebook private groups, paid directories) | No credentialed sessions or cookie harvesting; strictly public web pages only. |
| **Gumtree scraping** | Excluded in v1 due to aggressive anti-bot gates and non-business listing noise. |
| **Ignore `robots.txt` or hammer domains** | `RESPECT_ROBOTS_TXT=true` and `PER_DOMAIN_MIN_INTERVAL_SEC=1.0` are enforced by default. |
| **Fetch internal/private network URLs** | `validate_public_url` blocks loopback, RFC1918 private networks, cloud metadata (`169.254.169.254`), non-HTTP schemes, and non-standard ports both pre-request and post-redirect. |
| **Run LLMs, qualify leads, or send emails** | Strictly a stateless fetch/parse utility. All qualification, drafting, MongoDB persistence, and SMTP sending live in the AuthenticProfile Next.js app. |

---

## 3. Production Readiness & Scaling Boundaries

### Pre-Launch Live Verification (Do This Right After First Coolify Deploy)
1. **Verify `GET /health` and `401` Auth Gate** (see [Coolify Deployment Runbook](../runbooks/coolify-deployment-and-verification.md)).
2. **Test Live Directory Discovery from Your Coolify IP:**
   - Unit tests validate the universal directory parser against HTML fixtures, not live traffic. Run one live `POST /discover` call from Coolify against your target directories (e.g., Snupit, Brabys, Yellosa, Hotfrog ZA, Cylex ZA, or a custom `directoryUrl`) to verify your VPS IP is not blocked and listings parse cleanly.
3. **Test 2–3 Real SA Business Websites via `POST /fetch` and `POST /extract-contacts`:**
   - Confirm clean Markdown and expected `mailto:`/`tel:` extraction.

### Intentional v1 Scaling Limits & Upgrade Path
- **Single Worker (`--workers 1`):** `Dockerfile` runs 1 `uvicorn` worker so the in-memory `JobManager` (`GET /jobs/{id}`) and 10-minute page cache are consistent across requests. This comfortably serves early production traffic (1–50 concurrent users via `asyncio` + `MAX_CONCURRENT_FETCHES=8`).
- **Scaling Beyond 1 Container / Worker:** When traffic grows, replace the in-memory dicts in `app/jobs.py` and `app/fetcher.py` with **Redis** so multiple uvicorn workers or Coolify replicas share job state and cache.
- **Memory Budget for JS Rendering:** HTTP-only mode (`ENABLE_JS_RENDER=false`) runs comfortably in `512MB–1G` RAM. Enabling Playwright/Chromium (`INSTALL_BROWSER=true`, `ENABLE_JS_RENDER=true`) requires raising Coolify memory limits to `2G+` and lowering `MAX_CONCURRENT_FETCHES` to `3–4`.
