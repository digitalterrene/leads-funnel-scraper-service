## Summary
<!-- Briefly describe what this PR changes and why. -->

## Type of Change
- [ ] `feat`: New endpoint, parser, or capability
- [ ] `fix`: Bug fix or SSRF/security hardening
- [ ] `refactor`: Internal code restructuring without contract change
- [ ] `docs`: Architecture, ADR, or runbook update
- [ ] `chore`: Docker, dependency, or CI update

## Contract Compatibility Check
- [ ] Matches `src/lib/scraper/schemas.ts` in the AuthenticProfile Next.js app (no breaking schema drift)
- [ ] Breaking change (linked PR in AuthenticProfile Next.js repo: `#___`)

## Verification Evidence
<!-- Paste `pytest -v` output or curl smoke-test results. -->
```text

```

## Security & Hygiene Checklist
- [ ] No secrets, `.env` files, or API tokens committed
- [ ] SSRF guard (`app/security.py`) and Bearer auth intact
- [ ] `robots.txt` and per-domain rate limiting respected
- [ ] Docs / runbooks updated where applicable
