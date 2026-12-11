# ADR-0002: Zero-Trust SSRF, robots.txt, and Bearer Auth Boundary

- **Status:** Accepted
- **Date:** 2026-12-11

## Context
An HTTP-fetching microservice deployed on a VPS/Coolify host can be abused for Server-Side Request Forgery (SSRF) against internal Docker networks or cloud metadata endpoints if URLs are not strictly validated, or abused as an open proxy if left unauthenticated.

## Decision
1. Enforce constant-time Bearer token auth (`SCRAPER_API_TOKEN`) on all endpoints except `GET /health`.
2. Validate every URL (and post-redirect target) against `validate_public_url` in `app/security.py`, blocking private/loopback/link-local/metadata IPs, non-HTTP schemes, and non-standard ports.
3. Enforce `robots.txt` (`RESPECT_ROBOTS_TXT=true`) and per-domain rate limiting (`1.0s` default) inside `PageFetcher`.
4. Never return raw HTML to the Next.js LLM pipeline; convert to cleaned, length-bounded Markdown.

## Consequences
- **Positive:** Prevents open-proxy and SSRF attacks, respects site owners' crawl policies, and keeps LLM context clean and cheap.
- **Negative:** Sites that disallow bots in `robots.txt` return `403` and are gracefully skipped or dropped as `fetch_failed` by Leads Funnel v2.
