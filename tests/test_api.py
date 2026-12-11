from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.fetcher import FetchedPage
from app.main import app

MOCK_HTML = """
<html>
  <body>
    <h1>Hatfield Family Dental Studio</h1>
    <p>General dentistry in Hatfield, Pretoria. Email
       <a href="mailto:info@hatfielddental.co.za">info@hatfielddental.co.za</a>
       or call <a href="tel:0123628890">012 362 8890</a>.</p>
  </body>
</html>
"""


class FakeFetcher:
    async def fetch(self, url: str, *, render_js: bool = False, timeout_ms: int | None = None):
        return FetchedPage(
            final_url=url,
            status=200,
            html=MOCK_HTML,
            markdown="# Hatfield Family Dental Studio\n\nGeneral dentistry in Hatfield, Pretoria.",
            links=["mailto:info@hatfielddental.co.za", "tel:0123628890"],
            fetched_at=datetime.now(timezone.utc).isoformat(),
            error=None,
        )


def _override_settings() -> Settings:
    return Settings(scraper_api_token="test-secret-token")


def test_health_and_bearer_auth_and_contract_endpoints():
    app.dependency_overrides[get_settings] = _override_settings
    try:
        with TestClient(app) as client:
            app.state.fetcher = FakeFetcher()

            # 1. Health endpoint works without auth
            h = client.get("/health")
            assert h.status_code == 200
            assert h.json()["status"] == "ok"

            # 2. Protected endpoint rejects missing/wrong token
            unauth = client.post("/fetch", json={"url": "https://hatfielddental.co.za"})
            assert unauth.status_code == 401

            wrong = client.post(
                "/fetch",
                json={"url": "https://hatfielddental.co.za"},
                headers={"Authorization": "Bearer wrong-token"},
            )
            assert wrong.status_code == 401

            headers = {"Authorization": "Bearer test-secret-token"}

            # 3. POST /fetch returns exact Next.js contract
            f_res = client.post(
                "/fetch",
                json={"url": "https://hatfielddental.co.za", "renderJs": False, "timeoutMs": 10000},
                headers=headers,
            )
            assert f_res.status_code == 200
            f_body = f_res.json()
            assert f_body["finalUrl"].startswith("https://hatfielddental.co.za")
            assert f_body["status"] == 200
            assert "Hatfield Family Dental Studio" in f_body["markdown"]
            assert isinstance(f_body["links"], list)
            assert "fetchedAt" in f_body

            # 4. POST /extract-contacts returns provenance-backed contacts
            c_res = client.post(
                "/extract-contacts",
                json={"url": "https://hatfielddental.co.za", "maxPages": 2},
                headers=headers,
            )
            assert c_res.status_code == 200
            c_body = c_res.json()
            assert c_body["domain"] == "hatfielddental.co.za"
            vals = {c["value"] for c in c_body["contacts"]}
            assert "info@hatfielddental.co.za" in vals
            assert "+27123628890" in vals

            # 5. Async job submission + GET /jobs/{id} polling
            j_res = client.post(
                "/fetch",
                json={"url": "https://hatfielddental.co.za", "asyncJob": True},
                headers=headers,
            )
            assert j_res.status_code == 200
            job_id = j_res.json()["jobId"]
            assert job_id.startswith("job_")

            poll = client.get(f"/jobs/{job_id}", headers=headers)
            assert poll.status_code == 200
            assert poll.json()["status"] in ("queued", "running", "completed")
    finally:
        app.dependency_overrides.clear()
