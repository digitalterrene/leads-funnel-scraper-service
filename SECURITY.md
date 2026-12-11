# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.x` (`main`) | Yes |

## Security Boundaries & Defenses

Because this service fetches arbitrary public URLs on behalf of the AuthenticProfile Leads Funnel, it enforces strict defense-in-depth:

1. **Constant-Time Bearer Authentication:** Every endpoint except `GET /health` requires `Authorization: Bearer <SCRAPER_API_TOKEN>` verified via `secrets.compare_digest`.
2. **SSRF Protection (`app/security.py`):**
   - Only `http` and `https` schemes are allowed.
   - Embedded credentials (`user:pass@host`) and non-standard ports (anything outside `80`, `443`, `8080`, `8443`) are rejected.
   - Loopback (`127.0.0.1`, `::1`), RFC1918 private networks (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), cloud metadata (`169.254.169.254`, `metadata.google.internal`), and `.local` / `.internal` hostnames are blocked both pre-request and post-redirect.
3. **Non-Root Container Runtime:** The production Docker image runs as an unprivileged `appuser` account with bounded memory limits.
4. **Zero Secret Persistence:** `.env` files and credentials are excluded via `.gitignore` and `.dockerignore`.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities (especially SSRF bypasses or auth flaws).

Report privately to the repository maintainers with:
- Affected endpoint or module
- Minimal reproduction steps (payload / URL)
- Observed vs. expected behavior

We aim to acknowledge reports within **48 hours** and ship a patched Docker image as rapidly as possible.
