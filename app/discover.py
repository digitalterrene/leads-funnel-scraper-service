import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import quote_plus, urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from app.fetcher import PageFetcher
from app.schemas import DiscoverRequest, DiscoverResponse, RawListing

logger = logging.getLogger(__name__)

YELLOSA_BASE = "https://www.yellosa.co.za"
PHONE_RE = re.compile(r"(?:\+27|0027|0)[\s.-]?(?:\(?[1-8]\d\)?[\s.-]?\d{3}[\s.-]?\d{4})")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{2,190}\.[A-Za-z]{2,12}\b")
SOCIAL_HOSTS = (
    "facebook.com",
    "fb.com",
    "instagram.com",
    "linkedin.com",
    "wa.me",
    "api.whatsapp.com",
    "twitter.com",
    "x.com",
    "tiktok.com",
    "youtube.com",
)
CARD_CLASS_HINT_RE = re.compile(
    r"(listing|company|business|provider|vendor|member|directory|result|card|supplier|contractor|profile|item|entry)",
    re.IGNORECASE,
)
NAV_NOISE_TITLES = {
    "home",
    "about",
    "about us",
    "contact",
    "contact us",
    "login",
    "sign in",
    "sign up",
    "register",
    "privacy",
    "privacy policy",
    "terms",
    "terms of service",
    "search",
    "menu",
    "next",
    "previous",
    "read more",
    "view profile",
    "more info",
    "advertise",
}
LOCAL_BUSINESS_SCHEMA_TYPES = {
    "localbusiness",
    "organization",
    "corporation",
    "store",
    "plumber",
    "electrician",
    "dentist",
    "physician",
    "medicalbusiness",
    "legalservice",
    "accountingservice",
    "homeandconstructionbusiness",
    "professionalservice",
    "autorepair",
    "restaurant",
    "foodestablishment",
    "lodgingbusiness",
    "healthandbeautybusiness",
    "service",
    "place",
}


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")


def _clean_text(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _host_of(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower().removeprefix("www.")
    except Exception:
        return ""


def _is_social_url(url: str) -> bool:
    host = _host_of(url)
    return any(host == s or host.endswith(f".{s}") for s in SOCIAL_HOSTS)


def _extract_email(text: str) -> str | None:
    for m in EMAIL_RE.finditer(text):
        email = m.group(0).lower().rstrip(".,;:")
        if not any(email.startswith(p) for p in ("noreply", "no-reply", "sentry", "example")):
            return email
    return None


def _extract_phone(text: str) -> str | None:
    m = PHONE_RE.search(text)
    return m.group(0).strip() if m else None


def _parse_jsonld_listings(
    soup: BeautifulSoup,
    *,
    search_url: str,
    niche: str,
    area: str,
    source_name: str,
    limit: int,
) -> list[RawListing]:
    """Strategy 1: Extracts businesses from Schema.org JSON-LD (ItemList, LocalBusiness, Organization)."""
    now_iso = datetime.now(timezone.utc).isoformat()
    directory_host = _host_of(search_url)
    listings: list[RawListing] = []
    seen: set[str] = set()

    def collect_nodes(obj: object, out: list[dict]) -> None:
        if isinstance(obj, list):
            for item in obj:
                collect_nodes(item, out)
        elif isinstance(obj, dict):
            if isinstance(obj.get("@graph"), list):
                collect_nodes(obj["@graph"], out)
            if isinstance(obj.get("itemListElement"), list):
                for el in obj["itemListElement"]:
                    if isinstance(el, dict) and isinstance(el.get("item"), dict):
                        out.append(el["item"])
                    elif isinstance(el, dict):
                        out.append(el)
            out.append(obj)

    nodes: list[dict] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            payload = json.loads(raw)
        except Exception:
            continue
        collect_nodes(payload, nodes)

    for node in nodes:
        if len(listings) >= limit:
            break
        raw_type = node.get("@type")
        types = [raw_type] if isinstance(raw_type, str) else (raw_type if isinstance(raw_type, list) else [])
        norm_types = {str(t).lower().split("/")[-1] for t in types}
        if not (norm_types & LOCAL_BUSINESS_SCHEMA_TYPES):
            continue

        name = _clean_text(str(node.get("name", "")))
        if len(name) < 2 or len(name) > 160 or name.lower() in seen or name.lower() in NAV_NOISE_TITLES:
            continue

        raw_url = str(node.get("url", "") or "").strip()
        abs_url = urljoin(search_url, raw_url) if raw_url else search_url
        node_host = _host_of(abs_url)

        website: str | None = None
        social_urls: list[str] = []
        source_url = search_url

        if raw_url and node_host == directory_host:
            source_url = abs_url
        elif raw_url and _is_social_url(abs_url):
            social_urls.append(abs_url)
        elif raw_url and node_host and node_host != directory_host:
            website = abs_url

        same_as = node.get("sameAs")
        if isinstance(same_as, str):
            same_as = [same_as]
        if isinstance(same_as, list):
            for s in same_as:
                if isinstance(s, str) and s.startswith(("http://", "https://")):
                    if _is_social_url(s) and s not in social_urls:
                        social_urls.append(s)
                    elif not website and _host_of(s) != directory_host:
                        website = s

        addr_obj = node.get("address")
        address: str | None = None
        suburb: str | None = None
        city: str | None = None
        if isinstance(addr_obj, str):
            address = _clean_text(addr_obj)
        elif isinstance(addr_obj, dict):
            parts = [
                _clean_text(str(addr_obj.get(k, "")))
                for k in ("streetAddress", "addressLocality", "addressRegion")
                if addr_obj.get(k)
            ]
            address = ", ".join(p for p in parts if p) or None
            locality = _clean_text(str(addr_obj.get("addressLocality", "")))
            if locality:
                suburb = locality
                city = locality

        phone = _clean_text(str(node.get("telephone", ""))) or None
        email = _clean_text(str(node.get("email", ""))).removeprefix("mailto:") or None

        rating: float | None = None
        review_count: int | None = None
        agg = node.get("aggregateRating")
        if isinstance(agg, dict):
            try:
                rv = float(agg.get("ratingValue"))  # type: ignore[arg-type]
                if 0.0 <= rv <= 5.0:
                    rating = rv
            except Exception:
                pass
            try:
                rc = int(agg.get("reviewCount") or agg.get("ratingCount"))  # type: ignore[arg-type]
                if rc >= 0:
                    review_count = rc
            except Exception:
                pass

        seen.add(name.lower())
        listings.append(
            RawListing(
                name=name[:160],
                category=niche[:120],
                address=(address or f"{area}, South Africa")[:240],
                suburb=(suburb or area)[:100],
                city=(city or area)[:100],
                phone=phone[:40] if phone else None,
                email=email[:254] if email else None,
                website=website[:400] if website else None,
                socialUrls=social_urls[:10] if social_urls else None,
                rating=rating,
                reviewCount=review_count,
                businessStatus="OPERATIONAL",
                source=source_name[:60],
                sourceUrl=source_url,
                lastSeenAt=now_iso,
                rawPayload={"strategy": "jsonld", "searchUrl": search_url},
            )
        )

    return listings


def _parse_microdata_listings(
    soup: BeautifulSoup,
    *,
    search_url: str,
    niche: str,
    area: str,
    source_name: str,
    limit: int,
) -> list[RawListing]:
    """Strategy 2: Extracts businesses from Schema.org HTML Microdata (`itemscope` + `itemtype`)."""
    now_iso = datetime.now(timezone.utc).isoformat()
    directory_host = _host_of(search_url)
    listings: list[RawListing] = []
    seen: set[str] = set()

    for scope in soup.find_all(attrs={"itemscope": True, "itemtype": True}):
        if len(listings) >= limit:
            break
        itemtype = str(scope.get("itemtype", "")).lower()
        if not any(t in itemtype for t in ("localbusiness", "organization", "place", "service", "store")):
            continue

        name_el = scope.find(attrs={"itemprop": "name"})
        name = _clean_text(name_el.get_text(" ", strip=True) if name_el else "")
        if len(name) < 2 or len(name) > 160 or name.lower() in seen or name.lower() in NAV_NOISE_TITLES:
            continue

        tel_el = scope.find(attrs={"itemprop": "telephone"})
        phone = _clean_text(tel_el.get_text(" ", strip=True) if tel_el else "") or _extract_phone(
            scope.get_text(" ", strip=True)
        )
        email_el = scope.find(attrs={"itemprop": "email"})
        email = _clean_text(email_el.get_text(" ", strip=True) if email_el else "") or _extract_email(
            scope.get_text(" ", strip=True)
        )
        addr_el = scope.find(attrs={"itemprop": re.compile(r"(address|streetAddress)", re.I)})
        address = _clean_text(addr_el.get_text(" ", strip=True) if addr_el else "") or None

        website: str | None = None
        social_urls: list[str] = []
        source_url = search_url

        for a in scope.find_all("a", href=True):
            href = str(a.get("href", "")).strip()
            if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            abs_url = urljoin(search_url, href)
            h = _host_of(abs_url)
            if h == directory_host and source_url == search_url:
                source_url = abs_url
            elif _is_social_url(abs_url) and abs_url not in social_urls:
                social_urls.append(abs_url)
            elif not website and h and h != directory_host:
                website = abs_url

        seen.add(name.lower())
        listings.append(
            RawListing(
                name=name[:160],
                category=niche[:120],
                address=(address or f"{area}, South Africa")[:240],
                suburb=area[:100],
                city=area[:100],
                phone=phone[:40] if phone else None,
                email=email[:254] if email else None,
                website=website[:400] if website else None,
                socialUrls=social_urls[:10] if social_urls else None,
                businessStatus="OPERATIONAL",
                source=source_name[:60],
                sourceUrl=source_url,
                lastSeenAt=now_iso,
                rawPayload={"strategy": "microdata", "searchUrl": search_url},
            )
        )

    return listings


def _extract_card_listing(
    card: Tag,
    *,
    search_url: str,
    directory_host: str,
    niche: str,
    area: str,
    source_name: str,
    now_iso: str,
) -> RawListing | None:
    title_el = card.select_one("h2 a, h3 a, h4 a, h2, h3, h4, .title a, .name a, a[class*='title'], a[class*='name']")
    if not title_el:
        return None

    name = _clean_text(title_el.get_text(" ", strip=True))
    if len(name) < 3 or len(name) > 140 or name.lower() in NAV_NOISE_TITLES:
        return None
    # Skip sentences/paragraphs masquerading as titles
    if len(name.split()) > 12:
        return None

    card_text = _clean_text(card.get_text(" ", strip=True))
    if len(card_text) < 12 or len(card_text) > 3000:
        return None

    phone: str | None = None
    tel_a = card.select_one("a[href^='tel:']")
    if tel_a:
        phone = str(tel_a.get("href", "")).removeprefix("tel:").split("?")[0].strip()
    if not phone:
        phone = _extract_phone(card_text)

    email: str | None = None
    mail_a = card.select_one("a[href^='mailto:']")
    if mail_a:
        email = str(mail_a.get("href", "")).removeprefix("mailto:").split("?")[0].strip().lower()
    if not email:
        email = _extract_email(card_text)

    website: str | None = None
    social_urls: list[str] = []
    source_url = search_url

    if title_el.name == "a" and title_el.get("href"):
        t_abs = urljoin(search_url, str(title_el.get("href", "")).strip())
        t_host = _host_of(t_abs)
        if t_host == directory_host:
            source_url = t_abs
        elif _is_social_url(t_abs):
            social_urls.append(t_abs)
        elif t_host:
            website = t_abs

    for a in card.find_all("a", href=True):
        href = str(a.get("href", "")).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        abs_url = urljoin(search_url, href)
        h = _host_of(abs_url)
        if not h:
            continue
        if h == directory_host:
            if source_url == search_url and len(urlparse(abs_url).path.strip("/")) > 3:
                source_url = abs_url
        elif _is_social_url(abs_url):
            if abs_url not in social_urls:
                social_urls.append(abs_url)
        elif not website:
            website = abs_url

    addr_el = card.select_one(".address, [class*='address'], [class*='location'], address")
    address = _clean_text(addr_el.get_text(" ", strip=True)) if addr_el else None

    rating: float | None = None
    rating_el = card.select_one(".rate, .rating, [class*='rating']")
    if rating_el:
        m_rate = re.search(r"([0-5](?:\.\d)?)", rating_el.get_text(" ", strip=True))
        if m_rate:
            val = float(m_rate.group(1))
            if 0.0 <= val <= 5.0:
                rating = val

    # Must have at least ONE real business signal (phone, email, website, social, or address)
    if not any([phone, email, website, social_urls, address]):
        return None

    return RawListing(
        name=name[:160],
        category=niche[:120],
        address=(address or f"{area}, South Africa")[:240],
        suburb=area[:100],
        city=area[:100],
        phone=phone[:40] if phone else None,
        email=email[:254] if email else None,
        website=website[:400] if website else None,
        socialUrls=social_urls[:10] if social_urls else None,
        rating=rating,
        businessStatus="OPERATIONAL",
        source=source_name[:60],
        sourceUrl=source_url,
        lastSeenAt=now_iso,
        rawPayload={"strategy": "generic_cards", "searchUrl": search_url},
    )


def parse_generic_directory_html(
    html: str,
    *,
    search_url: str,
    niche: str,
    area: str,
    limit: int = 20,
    source_name: str | None = None,
) -> list[RawListing]:
    """
    Universal, multi-strategy directory parser capable of discovering businesses
    from virtually any public business or service-provider directory:
      1. Schema.org JSON-LD (`ItemList`, `LocalBusiness`, `Organization`)
      2. Schema.org HTML Microdata (`itemscope` + `itemtype`)
      3. Structural repeating business card / list-item heuristics
    """
    soup = BeautifulSoup(html, "lxml")
    directory_host = _host_of(search_url)
    resolved_source = source_name or directory_host or "directory"

    # Strip header/nav/footer boilerplate before heuristic card scanning
    # (JSON-LD is in <head>/<body> scripts so parse it first)
    jsonld_items = _parse_jsonld_listings(
        soup,
        search_url=search_url,
        niche=niche,
        area=area,
        source_name=resolved_source,
        limit=limit,
    )
    if jsonld_items:
        return jsonld_items[:limit]

    microdata_items = _parse_microdata_listings(
        soup,
        search_url=search_url,
        niche=niche,
        area=area,
        source_name=resolved_source,
        limit=limit,
    )
    if microdata_items:
        return microdata_items[:limit]

    for noise in soup.select("nav, header, footer, aside, script, style, noscript"):
        noise.decompose()

    now_iso = datetime.now(timezone.utc).isoformat()
    listings: list[RawListing] = []
    seen: set[str] = set()

    # Strategy 3: Semantic articles, class-hinted cards, and list items
    candidate_cards: list[Tag] = []
    for el in soup.find_all(["article", "li", "div", "tr"]):
        if not isinstance(el, Tag):
            continue
        classes = " ".join(el.get("class") or [])
        if el.name == "article" or CARD_CLASS_HINT_RE.search(classes):
            candidate_cards.append(el)
        elif el.name in ("li", "tr") and el.find(["h2", "h3", "h4", "a"]):
            candidate_cards.append(el)

    for card in candidate_cards:
        if len(listings) >= limit:
            break
        # Avoid wrapper containers that hold multiple sub-cards
        if len(card.find_all(["h2", "h3", "h4"])) > 3:
            continue
        item = _extract_card_listing(
            card,
            search_url=search_url,
            directory_host=directory_host,
            niche=niche,
            area=area,
            source_name=resolved_source,
            now_iso=now_iso,
        )
        if item and item.name.lower() not in seen:
            seen.add(item.name.lower())
            listings.append(item)

    return listings[:limit]


def parse_yellosa_listings_html(
    html: str,
    *,
    search_url: str,
    niche: str,
    area: str,
    limit: int = 20,
) -> list[RawListing]:
    """
    Parses Yellosa South Africa search results into structured `RawListing` objects,
    falling back automatically to the universal directory parser if Yellosa changes CSS classes.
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

        name = _clean_text(title_el.get_text(" ", strip=True))
        if not name or name.lower() in seen_names:
            continue
        seen_names.add(name.lower())

        href = str(title_el.get("href", "")).strip()
        source_url = urljoin(YELLOSA_BASE, href) if href else search_url

        addr_el = card.select_one(".address, .company_address, span[itemprop='streetAddress']")
        address = _clean_text(addr_el.get_text(" ", strip=True)) if addr_el else None

        phone: str | None = None
        tel_link = card.select_one("a[href^='tel:']")
        if tel_link:
            phone = str(tel_link.get("href", "")).removeprefix("tel:").strip()
        if not phone:
            phone_el = card.select_one(".phone, .company_phone, span[itemprop='telephone']")
            if phone_el:
                phone = _clean_text(phone_el.get_text(" ", strip=True))
        if not phone:
            phone = _extract_phone(card.get_text(" ", strip=True))

        website: str | None = None
        social_urls: list[str] = []
        for a in card.select("a[href^='http']"):
            link_href = str(a.get("href", "")).strip()
            if not link_href or "yellosa.co.za" in link_href.lower():
                continue
            if _is_social_url(link_href):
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

    if listings:
        return listings

    # Automatic fallback to universal parser if Yellosa updates its CSS structure
    return parse_generic_directory_html(
        html,
        search_url=search_url,
        niche=niche,
        area=area,
        limit=limit,
        source_name="yellosa",
    )


async def discover_directory_listings(
    fetcher: PageFetcher, req: DiscoverRequest
) -> DiscoverResponse:
    """
    Universal directory discovery:
    - If `req.directoryUrl` is provided, fetches that exact directory URL and extracts
      listings using the 3-strategy universal parser (JSON-LD -> Microdata -> Generic Cards).
    - Otherwise queries public South African business directories (Yellosa, Hotfrog ZA, Cylex ZA)
      while honoring SSRF guards and robots.txt.
    """
    if req.directoryUrl is not None:
        target_url = str(req.directoryUrl)
        page = await fetcher.fetch(target_url, render_js=False, timeout_ms=15_000)
        if page.status >= 400 or not page.html:
            logger.warning("Directory fetch returned %s for %s (%s)", page.status, target_url, page.error)
            return DiscoverResponse(listings=[])

        listings = parse_generic_directory_html(
            page.html,
            search_url=page.final_url,
            niche=req.niche,
            area=req.area,
            limit=req.limit,
        )
        if not listings:
            logger.warning(
                "Universal directory parser returned 0 listings for directoryUrl=%r (niche=%r, area=%r).",
                target_url,
                req.niche,
                req.area,
            )
        return DiscoverResponse(listings=listings)

    niche_q = quote_plus(req.niche.strip())
    area_q = quote_plus(req.area.strip())
    niche_slug = _slugify(req.niche)
    area_slug = _slugify(req.area)

    if req.source == "yellosa":
        candidate_urls = [
            ("yellosa", f"{YELLOSA_BASE}/category/{niche_slug}/city:{area_slug}"),
            ("yellosa", f"{YELLOSA_BASE}/search?what={niche_q}&where={area_q}"),
        ]
    else:
        # Multi-directory South Africa discovery
        candidate_urls = [
            ("yellosa", f"{YELLOSA_BASE}/category/{niche_slug}/city:{area_slug}"),
            ("yellosa", f"{YELLOSA_BASE}/search?what={niche_q}&where={area_q}"),
            ("hotfrog.co.za", f"https://www.hotfrog.co.za/search/{area_slug}/{niche_slug}"),
            ("cylex.net.za", f"https://www.cylex.net.za/s?q={niche_q}&c={area_q}"),
        ]

    merged: list[RawListing] = []
    seen_names: set[str] = set()

    for source_name, url in candidate_urls:
        if len(merged) >= req.limit:
            break
        page = await fetcher.fetch(url, render_js=False, timeout_ms=15_000)
        if page.status >= 400 or not page.html:
            logger.warning("Directory fetch returned %s for %s (%s)", page.status, url, page.error)
            continue

        remaining = req.limit - len(merged)
        if source_name == "yellosa":
            found = parse_yellosa_listings_html(
                page.html,
                search_url=page.final_url,
                niche=req.niche,
                area=req.area,
                limit=remaining,
            )
        else:
            found = parse_generic_directory_html(
                page.html,
                search_url=page.final_url,
                niche=req.niche,
                area=req.area,
                limit=remaining,
                source_name=source_name,
            )

        for item in found:
            key = item.name.lower()
            if key not in seen_names:
                seen_names.add(key)
                merged.append(item)
                if len(merged) >= req.limit:
                    break

    if not merged:
        logger.warning(
            "Directory discovery returned 0 listings for source=%r niche=%r area=%r — HTML structure or robots policy may have changed.",
            req.source,
            req.niche,
            req.area,
        )
    return DiscoverResponse(listings=merged)
