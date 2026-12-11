# Git Standards & Engineering Non-Negotiables

This repository follows the same Git hygiene standards as the main AuthenticProfile platform:

## 1. Zero Secrets in Version Control
Never commit:
- `.env`, `.env.local`, `.env.production`
- `SCRAPER_API_TOKEN` values or proxy credentials
- Private keys (`*.pem`, `*.key`) or diagnostic logs (`*.log`)

Always verify `git diff --cached` before committing.

## 2. Atomic, Conventional Commits
Every commit isolates a single logical change:
```text
<type>(<scope>): <imperative summary>
```
Examples:
- `feat(discover): add Yellosa search query fallback`
- `fix(security): prevent ValueError catch from swallowing SsrfBlockedError`
- `docs(runbook): add Coolify healthcheck and Playwright toggle steps`

## 3. Verification Before Merge
- `pytest -v` MUST pass 100%.
- Any SSRF, auth, or schema change MUST include unit tests in `tests/`.
