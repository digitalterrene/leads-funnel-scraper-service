# System Overview — AuthenticProfile Scraper Service

> **Related ADRs:** [ADR-0001: Decoupled FastAPI + Scrapling Microservice](../adr/0001-decoupled-fastapi-scrapling-microservice.md) | [ADR-0002: SSRF, robots.txt & Bearer Auth Boundary](../adr/0002-ssrf-robots-and-bearer-auth-boundary.md)

---

## 1. Role in the Platform

The **AuthenticProfile Scraper Service** is a stateless, independently deployed Python FastAPI + Scrapling microservice hosted on **Coolify (Docker)**. It owns all outbound web fetching, HTML-to-Markdown cleaning, multi-page contact extraction, and universal business/service-provider directory discovery (supporting any public directory such as Snupit, Brabys, Yellosa, Hotfrog ZA, Cylex ZA, or custom trade directories) so the main Next.js application on Vercel never bundles headless browsers or scrapes inside short-lived serverless functions.

---

## 2. System Topology

```mermaid
flowchart LR
    NextApp["AuthenticProfile Next.js (Vercel)\nHttpScraperClient (Zod validated)"]
    NextApp -->|"HTTPS + Bearer SCRAPER_API_TOKEN"| FastAPI["FastAPI Gateway\n(app/main.py)"]

    FastAPI --> Auth["Bearer Auth + Pydantic\n(app/security.py, app/schemas.py)"]
    FastAPI --> Jobs["Bounded Async Job Queue\n(app/jobs.py)"]
    FastAPI --> Fetcher["PageFetcher\n(app/fetcher.py)"]
    FastAPI --> Contacts["Multi-Page Contact Extractor\n(app/contacts.py)"]
    FastAPI --> Discover["Universal Directory Parser\n(app/discover.py)"]

    Contacts --> Fetcher
    Discover --> Fetcher

    Fetcher --> SSRF["SSRF URL/IP Guard\n(app/security.py)"]
    Fetcher --> Robots["Cached robots.txt Checker\n(app/robots.py)"]
    Fetcher --> Limiter["Per-Domain Rate Limiter\n(1 req/sec/host)"]
    Fetcher --> Scrapling["Scrapling Fetcher\n(Optional StealthyFetcher)"]
    Scrapling -->|"fallback on runtime error"| Httpx["httpx AsyncClient"]
    Scrapling --> Web[("Public SA Business Websites\n& Business Directories")]
```

---

## 3. Module Map

| Module | File | Responsibility |
| :--- | :--- | :--- |
| **Configuration** | `app/config.py` | Typed `pydantic-settings` configuration loaded from environment variables. |
| **API Contracts** | `app/schemas.py` | Pydantic v2 request/response schemas mirroring Next.js `src/lib/scraper/schemas.ts`. |
| **Security & Rate Limit** | `app/security.py` | Constant-time Bearer auth, SSRF URL/DNS/IP validator, per-domain rate limiter. |
| **Robots Compliance** | `app/robots.py` | 30-minute cached `robots.txt` fetcher and `can_fetch()` gate. |
| **Page Fetcher** | `app/fetcher.py` | Scrapling `Fetcher` + optional `StealthyFetcher`, `httpx` fallback, HTML-to-Markdown cleaner, link extractor, 10-min TTL page cache. |
| **Contact Extractor** | `app/contacts.py` | Probes homepage + `/contact` / `/about` subpages; extracts `mailto:`, `tel:` (ZA E.164 via `phonenumbers`), JSON-LD, regex contacts, and social profiles with snippets. |
| **Directory Discovery** | `app/discover.py` | Universal 3-strategy directory parser (JSON-LD → Microdata → generic cards) for any public business/provider directory; fails loudly in logs when 0 listings are returned. |
| **Background Jobs** | `app/jobs.py` | In-memory bounded async job manager (`max 200 jobs`, 30-min TTL) for `{ jobId }` polling. |
| **HTTP Entrypoint** | `app/main.py` | FastAPI lifespan, logging, and route bindings. |
