# Runbook: Incident Response & Troubleshooting

Quick triage guide for operational issues in `authenticprofile-scraper-service`.

---

## 1. Next.js Reports `Scraper service /fetch failed (401)`
- **Cause:** `SCRAPER_API_TOKEN` mismatch between Vercel (Next.js) and Coolify (Scraper Service), or trailing newline/whitespace in one of the env vars.
- **Fix:** Verify both secrets match exactly, redeploy/restart the Coolify container, and re-run the authenticated `curl` smoke test in [coolify-deployment-and-verification.md](coolify-deployment-and-verification.md).

## 2. Yellosa `/discover` Returns `0 listings`
- **Symptom:** Logs show `Yellosa parser returned 0 listings for niche=... area=...`.
- **Cause:** Upstream HTML card selectors changed, or `robots.txt` / rate limiting returned `403`/`429`.
- **Fix:**
  1. Check Coolify container logs for the exact HTTP status code returned by Yellosa.
  2. Never bypass CAPTCHAs or anti-bot gates; if markup selectors changed, update `parse_yellosa_listings_html` in `app/discover.py` with a new unit test fixture in `tests/test_discover.py`.

## 3. Container OOM / High Memory Usage
- **Cause:** `ENABLE_JS_RENDER=true` running concurrent Chromium instances inside a `1G` container limit.
- **Fix:**
  1. Lower `MAX_CONCURRENT_FETCHES` to `3` or `4`.
  2. Increase Coolify memory limit to `2G` if JS rendering is enabled, or set `ENABLE_JS_RENDER=false` for lightweight HTTP-only scraping.

## 4. Legitimate URL Blocked with `400 SSRF check blocked URL`
- **Cause:** Target URL uses a non-standard port, redirects to an internal hostname, or fails DNS resolution.
- **Fix:** Confirm the URL resolves to a public IPv4/IPv6 address on ports `80`/`443`/`8080`/`8443`. Never disable `validate_public_url` in production.
