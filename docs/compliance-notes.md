# POPIA & Responsible Scraping Compliance Notes

> **Disclaimer:** This document outlines engineering controls implemented in `authenticprofile-scraper-service` to support responsible public B2B discovery in South Africa. **It is not legal advice.**

---

## 1. Stateless Processing & Data Minimisation
- This service has **no database** and does not permanently store scraped personal data.
- Fetched pages are held only in a short-lived in-memory cache (`CACHE_TTL_SECONDS`, default `600s`) and background job results expire after 30 minutes (`app/jobs.py`).
- Raw HTML is stripped of scripts/styles and converted to length-bounded Markdown before returning to the caller.

## 2. Provenance-First Contact Extraction
- Every contact returned by `/extract-contacts` includes `source_url`, `found_via` (`mailto`, `tel`, `jsonld`, `regex`), and a short `snippet` so the downstream Leads Funnel can record exact provenance and purpose under POPIA.
- Junk/automated addresses (`noreply@`, `sentry.io`, image filenames) are filtered out automatically, and role-based addresses (`info@`, `quotes@`, `sales@`) are tagged with `subtype: "role"`.

## 3. Respecting `robots.txt` & Source Terms
- `RESPECT_ROBOTS_TXT=true` is enabled by default and enforced inside `PageFetcher` (`app/robots.py`).
- `DomainRateLimiter` enforces at least `1.0s` between requests to the same hostname so small South African business sites are never overloaded.
- **Gumtree is intentionally excluded** from `/discover` in v1.
- Parsers fail loudly in logs when a directory returns zero listings rather than attempting to circumvent access controls or CAPTCHAs.
