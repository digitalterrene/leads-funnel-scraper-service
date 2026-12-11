import logging
import re
from datetime import datetime, timezone
from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from app.fetcher import PageFetcher
from app.schemas import DiscoverRequest, DiscoverResponse, RawListing

logger = logging.getLogger(__name__)

YELLOSA_BASE = "https://www.yellosa.co.za"
PHONE_RE = re.compile(r"(?:\+27|0)[\s.-]?(?:\(?[1-8]\d\)?[\s.-]?\d{3}[\s.-]?\d{4})")


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")


def parse_yellosa_listings_html(
    html: str,
    *,
    search_url: str,
    niche: str,
    area: str,
    limit: int = 20,
) -> list[RawListing]:
    """
    Parses Yellosa South Africa search results into structured `RawListing` objects.
    Designed to handle common Yellosa `.company` card markup cleanly without guessing data.
    """
    soup = BeautifulSoup(html, "lxml")
    now_iso = datetime.now(timezone.utc).isoformat()
    listings: list[RawListing] = []
    seen_names: set[str] = set()

    cards = soup.select("div.company, article.company, div.company_with_img, li.company")
    for card in cards:
        if len(listings) >= limit:
            break

        title_el = card.select_one("h3 a, h4 a, .company_name a, a.company_title")
        if not title_el:
            continue

        name = re.sub(r"\s+", " ", title_el.get_text(" ", strip=True)).strip()
        if not name or name.lower() in seen_names:
            continue
        seen_names.add(name.lower())

        href = str(title_el.get("href", "")).strip()
        source_url = urljoin(YELLOSA_BASE, href) if href else search_url

        addr_el = card.select_one(".address, .company_address, span[itemprop='streetAddress']")
        address = re.sub(r"\s+", " ", addr_el.get_text(" ", strip=True)).strip() if addr_el else None

        phone: str | None = None
        tel_link = card.select_one("a[href^='tel:']")
        if tel_link:
            phone = str(tel_link.get("href", "")).removeprefix("tel:").strip()
        if not phone:
            phone_el = card.select_one(".phone, .company_phone, span[itemprop='telephone']")
            if phone_el:
                phone = re.sub(r"\s+", " ", phone_el.get_text(" ", strip=True)).strip()
        if not phone:
            card_text = card.get_text(" ", strip=True)
            match = PHONE_RE.search(card_text)
            if match:
                phone = match.group(0).strip()

        website: str | None = None
        social_urls: list[str] = []
        for a in card.select("a[href^='http']"):
            link_href = str(a.get("href", "")).strip()
            if not link_href or "yellosa.co.za" in link_href.lower():
                continue
            if any(s in link_href.lower() for s in ("facebook.com", "instagram.com", "linkedin.com", "wa.me")):
                if link_href not in social_urls:
                    social_urls.append(link_href)
            elif not website:
                website = link_href

        rating: float | None = None
        rating_el = card.select_one(".rate, .rating, span[itemprop='ratingValue']")
        if rating_el:
            m_rate = re.search(r"([0-5](?:\.\d)?)", rating_el.get_text(" ", strip=True))
            if m_rate:
                val = float(m_rate.group(1))
                if 0.0 <= val <= 5.0:
                    rating = val

        listings.append(
            RawListing(
                name=name[:160],
                category=niche[:120],
                address=address[:240] if address else f"{area}, South Africa",
                suburb=area[:100],
                city=area[:100],
                phone=phone[:40] if phone else None,
                website=website[:400] if website else None,
                socialUrls=social_urls[:10] if social_urls else None,
                rating=rating,
                businessStatus="OPERATIONAL",
                source="yellosa",
                sourceUrl=source_url,
                lastSeenAt=now_iso,
                rawPayload={"searchUrl": search_url},
            )
        )

    return listings


async def discover_directory_listings(
    fetcher: PageFetcher, req: DiscoverRequest
) -> DiscoverResponse:
    """
    Discovers South African business listings from Yellosa.
    Honors robots.txt via PageFetcher and logs loudly when zero listings are extracted.
    """
    niche_q = quote_plus(req.niche.strip())
    area_slug = _slugify(req.area)

    # Try category+location URL first, then standard search query
    candidate_urls = [
        f"{YELLOSA_BASE}/category/{_slugify(req.niche)}/city:{area_slug}",
        f"{YELLOSA_BASE}/search?what={niche_q}&where={quote_plus(req.area.strip())}",
    ]

    for url in candidate_urls:
        page = await fetcher.fetch(url, render_js=False, timeout_ms=15_000)
        if page.status >= 400 or not page.html:
            logger.warning("Yellosa fetch returned %s for %s (%s)", page.status, url, page.error)
            continue

        listings = parse_yellosa_listings_html(
            page.html,
            search_url=page.final_url,
            niche=req.niche,
            area=req.area,
            limit=req.limit,
        )
        if listings:
            return DiscoverResponse(listings=listings)

    logger.warning(
        "Yellosa parser returned 0 listings for niche=%r area=%r — HTML structure or robots policy may have changed.",
        req.niche,
        req.area,
    )
    return DiscoverResponse(listings=[])
