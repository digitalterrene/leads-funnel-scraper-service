# AuthenticProfile Scraper Service

Standalone **FastAPI + Scrapling** microservice powering the AuthenticProfile **Leads Funnel v2** pipeline. Designed to deploy independently via **Coolify / Docker** so web fetching, HTML-to-Markdown cleaning, contact extraction, and South African directory discovery stay completely decoupled from the main Next.js app on Vercel.

---

## Documentation Map (4-Tier Architecture)

| Tier | Document | Purpose |
| :--- | :--- | :--- |
| **Tier 1 — Governance** | [CONTRIBUTING.md](CONTRIBUTING.md) | Local setup, branching, Conventional Commits, contract parity. |
| | [SECURITY.md](SECURITY.md) | SSRF posture, Bearer auth, vulnerability reporting SLA. |
| | [docs/git-standards.md](docs/git-standards.md) | Zero-leak git hygiene & pre-commit verification gates. |
| **Tier 2 — Architecture** | [docs/architecture/system-overview.md](docs/architecture/system-overview.md) | C4 system diagram, module map, Scrapling + `httpx` fallback. |
| | [docs/architecture/api-standards.md](docs/architecture/api-standards.md) | Full HTTP/JSON contract matching Next.js Zod schemas. |
| | [docs/architecture/security-and-auth.md](docs/architecture/security-and-auth.md) | SSRF guard, `robots.txt`, rate limiting, container hardening. |
| | [docs/architecture/capabilities-and-limits.md](docs/architecture/capabilities-and-limits.md) | Supported tasks with examples, non-goals, and scaling limits. |
| **Tier 3 — ADRs** | [docs/adr/README.md](docs/adr/README.md) | Architecture Decision Records log (`0000`–`0002`). |
| **Tier 4 — Operations** | [docs/runbooks/coolify-deployment-and-verification.md](docs/runbooks/coolify-deployment-and-verification.md) | Coolify Docker deploy, env vars, smoke tests, rollback. |
| | [docs/runbooks/incident-response.md](docs/runbooks/incident-response.md) | Triage for 401 auth errors, 0-listing alerts, OOM, SSRF blocks. |
| | [docs/compliance-notes.md](docs/compliance-notes.md) | POPIA stateless design, provenance, `robots.txt` compliance. |

---

## Quick Start (Local Development)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

Run the test suite:
```powershell
pytest -v
```

---

## Endpoints Summary

All endpoints except `/health` require `Authorization: Bearer <SCRAPER_API_TOKEN>` when `SCRAPER_API_TOKEN` is configured.

| Method & Path | Purpose |
| :--- | :--- |
| `GET /health` | Container & Coolify healthcheck (unauthenticated). |
| `POST /fetch` | Fetches a public URL via Scrapling and returns cleaned Markdown + normalized links. |
| `POST /extract-contacts` | Probes homepage + `/contact` / `/about` subpages for provenance-backed emails, ZA E.164 phones, and socials. |
| `POST /discover` | Universal directory discovery from any public business/provider `directoryUrl` (e.g. Snupit, Brabys, Yellosa, Hotfrog, Cylex, trade lists) or automatic multi-directory ZA search. |
| `GET /jobs/{jobId}` | Polls async jobs submitted with `"asyncJob": true`. |

---

## Connecting to AuthenticProfile (Vercel)

Once deployed on Coolify (see [Coolify Deployment Runbook](docs/runbooks/coolify-deployment-and-verification.md)), add these two environment variables to your AuthenticProfile Next.js project:

```env
SCRAPER_BASE_URL=https://scraper.yourdomain.com
SCRAPER_API_TOKEN=<same-secret-as-coolify>
```
