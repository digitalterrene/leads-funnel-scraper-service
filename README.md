# AuthenticProfile Scraper Service

Standalone **FastAPI + Scrapling** microservice that powers the AuthenticProfile **Leads Funnel v2** pipeline. Deployed independently (e.g. on Coolify / Docker) so scraping, HTML-to-Markdown cleaning, and contact extraction stay completely decoupled from the Next.js app on Vercel.

## Endpoints

All endpoints except `/health` require `Authorization: Bearer <SCRAPER_API_TOKEN>` when `SCRAPER_API_TOKEN` is set.

| Method & Path | Purpose |
| :--- | :--- |
| `GET /health` | Container & Coolify healthcheck (no auth required). |
| `POST /fetch` | Fetches a public URL via Scrapling (respecting SSRF guard, `robots.txt`, and per-domain rate limiting) and returns clean Markdown + normalized links. |
| `POST /extract-contacts` | Probes homepage + up to `maxPages` (`/contact`, `/about`) and extracts provenance-backed emails, South African E.164 phones, and social profiles (`mailto`, `tel`, `jsonld`, `regex`). |
| `POST /discover` | Discovers South African business listings from Yellosa (`source: "yellosa"`). |
| `GET /jobs/{jobId}` | Polls async background jobs started with `"asyncJob": true`. |

## Local Development

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Run tests:
```bash
pytest -v
```

## Deploying on Coolify (Docker)

1. Push this repository to its own GitHub repo (e.g. `authenticprofile-scraper-service`).
2. In **Coolify**, create a new **Resource → Public/Private Git Repository** using **Dockerfile** (or **Docker Compose** with `docker-compose.yml`).
3. Set environment variables in Coolify:
   - `SCRAPER_API_TOKEN` — generate a strong random secret (e.g. `openssl rand -hex 32`).
   - `RESPECT_ROBOTS_TXT=true`
   - `ENABLE_JS_RENDER=false` *(set `INSTALL_BROWSER=true` build arg + `ENABLE_JS_RENDER=true` only if you need Playwright/Chromium JS rendering)*
4. Set the healthcheck path to `/health` on port `8000` and assign a domain (e.g. `https://scraper.yourdomain.com`).
5. In your **AuthenticProfile Next.js** project (Vercel + local `.env`), set:
   ```env
   SCRAPER_BASE_URL=https://scraper.yourdomain.com
   SCRAPER_API_TOKEN=<same-secret-as-above>
   ```
   The Next.js `getScraperClient()` factory will automatically switch from `MockScraperClient` to `HttpScraperClient`.
