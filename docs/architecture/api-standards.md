# API Standards & Contract Reference

Every request and response in `app/schemas.py` is kept in strict 1-to-1 parity with `src/lib/scraper/schemas.ts` in the AuthenticProfile Next.js repository. All responses are treated as untrusted input and re-validated with Zod on the Next.js side.

---

## Authentication

- `GET /health` — **Public** (unauthenticated so Coolify and Docker healthchecks succeed without secrets).
- All other endpoints — Require header `Authorization: Bearer <SCRAPER_API_TOKEN>` when `SCRAPER_API_TOKEN` is non-empty. Missing or mismatched tokens return `401 Unauthorized`.

---

## Endpoints

### 1. `GET /health`
Returns runtime health and capability flags.
```json
{
  "status": "ok",
  "service": "authenticprofile-scraper-service",
  "version": "1.0.0",
  "scraplingAvailable": true,
  "renderJsEnabled": false,
  "robotsTxtEnforced": true
}
```

### 2. `POST /fetch`
Fetches a public URL, cleans HTML to Markdown, and extracts normalized links.

**Request:**
```json
{
  "url": "https://centurionsolar.co.za",
  "renderJs": false,
  "timeoutMs": 15000,
  "asyncJob": false
}
```
**Response (`200 OK`):**
```json
{
  "finalUrl": "https://centurionsolar.co.za/",
  "status": 200,
  "markdown": "# Centurion Solar & Backup Power...",
  "links": ["https://centurionsolar.co.za/contact", "mailto:quotes@centurionsolar.co.za"],
  "fetchedAt": "2026-12-11T09:00:00+00:00",
  "error": null
}
```

### 3. `POST /extract-contacts`
Fetches the root page and up to `maxPages - 1` contact/about subpages on the same domain, returning deduplicated, provenance-backed contacts.

**Request:**
```json
{
  "url": "https://centurionsolar.co.za",
  "maxPages": 4,
  "asyncJob": false
}
```
**Response (`200 OK`):**
```json
{
  "domain": "centurionsolar.co.za",
  "contacts": [
    {
      "value": "quotes@centurionsolar.co.za",
      "type": "email",
      "subtype": "role",
      "source_url": "https://centurionsolar.co.za/contact",
      "found_via": "mailto",
      "snippet": "quotes@centurionsolar.co.za",
      "confidence": "high"
    },
    {
      "value": "+27126543210",
      "type": "phone",
      "subtype": "landline",
      "source_url": "https://centurionsolar.co.za/contact",
      "found_via": "jsonld",
      "snippet": "JSON-LD telephone: +27 12 654 3210",
      "confidence": "high"
    }
  ]
}
```

### 4. `POST /discover`
Discovers businesses from **any public business/service-provider directory** (`directoryUrl`) or automatically queries South African directories (`yellosa`, `hotfrog.co.za`, `cylex.net.za`) when `directoryUrl` is omitted. Gumtree is intentionally excluded in v1.

**Request:**
```json
{
  "source": "directory",
  "directoryUrl": "https://www.snupit.co.za/pretoria/plumbers",
  "niche": "plumbers",
  "area": "Centurion",
  "limit": 20,
  "asyncJob": false
}
```
**Response (`200 OK`):**
```json
{
  "listings": [
    {
      "name": "Waterkloof Emergency Plumbing",
      "category": "plumbers",
      "address": "12 Waterkloof Rd, Waterkloof, Pretoria",
      "suburb": "Centurion",
      "city": "Centurion",
      "phone": "082 441 7788",
      "website": null,
      "socialUrls": ["https://www.facebook.com/waterkloofplumbing"],
      "rating": 4.7,
      "businessStatus": "OPERATIONAL",
      "source": "yellosa",
      "sourceUrl": "https://www.yellosa.co.za/company/12345/waterkloof-plumbing",
      "lastSeenAt": "2026-12-11T09:00:00+00:00"
    }
  ]
}
```

### 5. `GET /jobs/{job_id}`
Polls an async job created by passing `"asyncJob": true` to `/fetch`, `/extract-contacts`, or `/discover`.

**Response (`200 OK`):**
```json
{
  "jobId": "job_a1b2c3d4e5f6",
  "status": "completed",
  "result": { "...": "..." },
  "error": null
}
```
Returns `404 Not Found` if the job ID does not exist or has expired (30-minute TTL).
