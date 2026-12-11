# Contributing to AuthenticProfile Scraper Service

Thank you for contributing to the **AuthenticProfile Scraper Service** — the standalone Python FastAPI + Scrapling microservice powering AuthenticProfile's Leads Funnel v2.

This repository adheres to **Senior Repository Standards** for predictable, defensible, zero-leak engineering.

---

## 1. Development Environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

Run the full test suite before every commit:
```powershell
pytest -v
```

---

## 2. Branching Strategy

Never commit feature or bugfix work directly to `main` once the repository is live on GitHub. Cut a short-lived branch using strict prefixes:

- `feat/<scope>-<description>` (e.g. `feat/discover-yellosa-pagination`)
- `fix/<scope>-<description>` (e.g. `fix/security-ssrf-ip-literal-check`)
- `refactor/<scope>-<description>` (e.g. `refactor/fetcher-cache-eviction`)
- `docs/<scope>-<description>` (e.g. `docs/runbook-coolify-healthchecks`)
- `chore/<scope>-<description>` (e.g. `chore/deps-upgrade-scrapling`)

---

## 3. Conventional Commits & Chain-of-Thought (CoT)

All commits MUST follow Conventional Commits:

```text
<type>(<scope>): <imperative summary>

[Optional CoT body: root cause, trade-offs, and verification proof]
```

Approved types: `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `style`, `chore`.

See [docs/git-standards.md](docs/git-standards.md) for full git hygiene rules.

---

## 4. Contract Parity with AuthenticProfile Next.js

Every request/response schema in `app/schemas.py` MUST stay 1-to-1 compatible with `src/lib/scraper/schemas.ts` in the main AuthenticProfile repository (`temporary.authenticprofile.com`). Any breaking field rename or removal requires:
1. A coordinated update in both repositories.
2. An ADR in `docs/adr/` if the contract boundary changes materially.
3. Updated contract tests in `tests/test_api.py`.

---

## 5. Pre-Commit Quality Gates

Before opening a PR, verify:
1. `pytest -v` passes 100% with zero failures.
2. `git status` and `git diff --cached` contain **no** `.env` files, API tokens, or local `.venv/` artifacts.
3. Any new endpoint or security control is documented in `docs/architecture/` and `docs/runbooks/`.
