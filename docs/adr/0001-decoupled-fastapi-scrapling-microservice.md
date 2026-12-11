# ADR-0001: Decoupled FastAPI + Scrapling Microservice on Coolify

- **Status:** Accepted
- **Date:** 2026-12-11

## Context
Running headless browsers or heavy scraping libraries inside the main AuthenticProfile Next.js app on Vercel causes serverless timeout limits, bloated bundles, and fragile bot-detection failures on South African business sites and directories.

## Decision
Deploy a **separate, standalone Python FastAPI + Scrapling microservice** in its own Git repository and host it via Docker on **Coolify**. The Next.js app communicates strictly over HTTPS using `HttpScraperClient` (`SCRAPER_BASE_URL`, `SCRAPER_API_TOKEN`) and validates every response with Zod, falling back to `MockScraperClient` in local dev/CI.

## Consequences
- **Positive:** Zero scraping dependencies bundled into Next.js; independent scaling and Docker memory limits on Coolify; clean HTTP/JSON contract; fast local testing via `MockScraperClient`.
- **Negative:** Requires managing a second deployment and keeping `app/schemas.py` in sync with `src/lib/scraper/schemas.ts`.

## Alternatives Considered
1. **Puppeteer inside Next.js API routes:** Rejected due to Vercel bundle limits, 18s+ navigation timeouts, and anti-bot blocks.
2. **Monorepo subfolder inside Next.js repo:** Rejected per user requirement to keep deployment and repo lifecycle completely decoupled.
