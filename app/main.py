import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status

from app.config import Settings, get_settings
from app.contacts import extract_contacts_for_site
from app.discover import discover_directory_listings
from app.fetcher import SCRAPLING_AVAILABLE, PageFetcher
from app.jobs import JobManager
from app.schemas import (
    DiscoverRequest,
    DiscoverResponse,
    ExtractContactsRequest,
    ExtractContactsResponse,
    FetchRequest,
    FetchResponse,
    JobResponse,
)
from app.security import verify_bearer_token

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("authenticprofile.scraper")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.fetcher = PageFetcher(settings)
    app.state.jobs = JobManager()
    logger.info(
        "AuthenticProfile Scraper Service started (scrapling=%s, robots=%s, js_render=%s)",
        SCRAPLING_AVAILABLE,
        settings.respect_robots_txt,
        settings.enable_js_render,
    )
    yield


app = FastAPI(
    title="AuthenticProfile Scraper Service",
    version="1.0.0",
    description="Standalone FastAPI + Scrapling microservice for Leads Funnel v2.",
    lifespan=lifespan,
)


def _get_fetcher() -> PageFetcher:
    return app.state.fetcher


def _get_jobs() -> JobManager:
    return app.state.jobs


@app.get("/health")
async def health(settings: Settings = Depends(get_settings)):
    return {
        "status": "ok",
        "service": "authenticprofile-scraper-service",
        "version": "1.0.0",
        "scraplingAvailable": SCRAPLING_AVAILABLE,
        "renderJsEnabled": settings.enable_js_render,
        "robotsTxtEnforced": settings.respect_robots_txt,
    }


@app.post(
    "/fetch",
    response_model=FetchResponse | JobResponse,
    dependencies=[Depends(verify_bearer_token)],
)
async def fetch_page(
    req: FetchRequest,
    fetcher: PageFetcher = Depends(_get_fetcher),
    jobs: JobManager = Depends(_get_jobs),
):
    async def _run() -> FetchResponse:
        page = await fetcher.fetch(
            str(req.url),
            render_js=req.renderJs,
            timeout_ms=req.timeoutMs,
        )
        return FetchResponse(
            finalUrl=page.final_url,
            status=page.status,
            markdown=page.markdown,
            links=page.links,
            fetchedAt=page.fetched_at,
            error=page.error,
        )

    if req.asyncJob:
        return jobs.submit(_run)
    return await _run()


@app.post(
    "/extract-contacts",
    response_model=ExtractContactsResponse | JobResponse,
    dependencies=[Depends(verify_bearer_token)],
)
async def extract_contacts(
    req: ExtractContactsRequest,
    fetcher: PageFetcher = Depends(_get_fetcher),
    jobs: JobManager = Depends(_get_jobs),
):
    async def _run() -> ExtractContactsResponse:
        return await extract_contacts_for_site(fetcher, str(req.url), max_pages=req.maxPages)

    if req.asyncJob:
        return jobs.submit(_run)
    return await _run()


@app.post(
    "/discover",
    response_model=DiscoverResponse | JobResponse,
    dependencies=[Depends(verify_bearer_token)],
)
async def discover(
    req: DiscoverRequest,
    fetcher: PageFetcher = Depends(_get_fetcher),
    jobs: JobManager = Depends(_get_jobs),
):
    async def _run() -> DiscoverResponse:
        return await discover_directory_listings(fetcher, req)

    if req.asyncJob:
        return jobs.submit(_run)
    return await _run()


@app.get(
    "/jobs/{job_id}",
    response_model=JobResponse,
    dependencies=[Depends(verify_bearer_token)],
)
async def get_job_status(job_id: str, jobs: JobManager = Depends(_get_jobs)):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id!r} not found or expired.",
        )
    return job
