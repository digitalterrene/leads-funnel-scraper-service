import json
import re
from urllib.parse import urljoin, urlparse

import phonenumbers
from bs4 import BeautifulSoup

from app.fetcher import FetchedPage, PageFetcher
from app.schemas import ContactItem, ExtractContactsResponse

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{2,190}\.[A-Za-z]{2,12}\b")
ZA_PHONE_RE = re.compile(r"(?:\+27|0027|0)[\s.-]?(?:\(?[1-8]\d\)?[\s.-]?\d{3}[\s.-]?\d{4})")

JUNK_EMAIL_PREFIXES = (
    "noreply",
    "no-reply",
    "donotreply",
    "bounce",
    "mailer-daemon",
    "postmaster",
    "example",
    "test",
    "sentry",
    "wixpress",
)
JUNK_EMAIL_DOMAINS = {
    "example.com",
    "example.co.za",
    "sentry.io",
    "wixpress.com",
    "wordpress.com",
    "w3.org",
    "schema.org",
}
ROLE_EMAIL_PREFIXES = {
    "info",
    "sales",
    "hello",
    "contact",
    "admin",
    "quotes",
    "quote",
    "bookings",
    "booking",
    "enquiries",
    "enquiry",
    "support",
    "reception",
    "office",
    "orders",
}
SOCIAL_DOMAINS = {
    "facebook.com": "facebook",
    "fb.com": "facebook",
    "instagram.com": "instagram",
    "linkedin.com": "linkedin",
    "wa.me": "whatsapp",
    "api.whatsapp.com": "whatsapp",
    "twitter.com": "x",
    "x.com": "x",
    "tiktok.com": "tiktok",
    "youtube.com": "youtube",
}
CONTACT_PATH_HINTS = ("contact", "about", "get-in-touch", "reach-us", "locations", "team")


def _clean_snippet(text: str, max_len: int = 240) -> str:
    compact = re.sub(r"\s+", " ", text or "").strip()
    return compact[:max_len]


def _normalize_email(raw: str) -> tuple[str, str] | None:
    email = raw.strip().lower().rstrip(".,;:)")
    if not EMAIL_RE.fullmatch(email):
        return None
    if re.search(r"\.(png|jpe?g|gif|svg|webp|css|js)$", email):
        return None
    local, domain = email.split("@", 1)
    if domain in JUNK_EMAIL_DOMAINS or any(local.startswith(p) for p in JUNK_EMAIL_PREFIXES):
        return None
    subtype = "role" if local in ROLE_EMAIL_PREFIXES else "general"
    return email, subtype


def _normalize_za_phone(raw: str) -> tuple[str, str] | None:
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        parsed = phonenumbers.parse(cleaned, "ZA")
        if not phonenumbers.is_valid_number(parsed):
            return None
        e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        national = str(parsed.national_number)
        if re.match(r"^(80\d|86[012])", national):
            subtype = "non_direct"
        elif re.match(r"^(6\d|7\d|8[1-5])", national):
            subtype = "mobile"
        elif re.match(r"^([1-5]\d|87)", national):
            subtype = "landline"
        else:
            subtype = "unknown"
        return e164, subtype
    except phonenumbers.NumberParseException:
        return None


def _detect_social(url: str) -> tuple[str, str] | None:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return None
        host = (parsed.hostname or "").lower().removeprefix("www.")
        for domain, subtype in SOCIAL_DOMAINS.items():
            if host == domain or host.endswith(f".{domain}"):
                # Skip generic share intents or root homepages
                if len(parsed.path.strip("/")) < 2:
                    return None
                if any(tok in parsed.path.lower() for tok in ("sharer", "intent/tweet", "share")):
                    return None
                return url.split("#")[0], subtype
    except Exception:
        return None
    return None


def extract_contacts_from_html(html: str, source_url: str) -> list[ContactItem]:
    """Extracts provenance-backed emails, ZA phones, and social profiles from a single HTML page."""
    soup = BeautifulSoup(html, "lxml")
    contacts: dict[tuple[str, str], ContactItem] = {}

    def add(item: ContactItem) -> None:
        key = (item.type, item.value.lower())
        existing = contacts.get(key)
        rank = {"high": 3, "medium": 2, "low": 1}
        if not existing or rank[item.confidence] > rank[existing.confidence]:
            contacts[key] = item

    # 1. Explicit mailto:, tel:, and social <a href="...">
    for a in soup.find_all("a", href=True):
        href = str(a.get("href", "")).strip()
        anchor_text = _clean_snippet(a.get_text(" ", strip=True) or href)

        if href.lower().startswith("mailto:"):
            raw_email = href[7:].split("?")[0]
            norm = _normalize_email(raw_email)
            if norm:
                add(
                    ContactItem(
                        value=norm[0],
                        type="email",
                        subtype=norm[1],
                        source_url=source_url,
                        found_via="mailto",
                        snippet=anchor_text or f"mailto:{norm[0]}",
                        confidence="high",
                    )
                )
        elif href.lower().startswith("tel:"):
            raw_phone = href[4:].split("?")[0]
            norm = _normalize_za_phone(raw_phone)
            if norm:
                add(
                    ContactItem(
                        value=norm[0],
                        type="phone",
                        subtype=norm[1],
                        source_url=source_url,
                        found_via="tel",
                        snippet=anchor_text or f"tel:{raw_phone}",
                        confidence="high",
                    )
                )
        else:
            abs_url = urljoin(source_url, href)
            social = _detect_social(abs_url)
            if social:
                add(
                    ContactItem(
                        value=social[0],
                        type="social",
                        subtype=social[1],
                        source_url=source_url,
                        found_via="regex",
                        snippet=anchor_text or social[0],
                        confidence="high",
                    )
                )

    # 2. Structured JSON-LD (LocalBusiness / Organization)
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw_json = script.string or script.get_text() or ""
        if not raw_json.strip():
            continue
        try:
            payload = json.loads(raw_json)
        except Exception:
            continue

        nodes = payload if isinstance(payload, list) else [payload]
        for node in list(nodes):
            if isinstance(node, dict) and isinstance(node.get("@graph"), list):
                nodes.extend(node["@graph"])

        for node in nodes:
            if not isinstance(node, dict):
                continue
            email_val = node.get("email")
            if isinstance(email_val, str):
                norm = _normalize_email(email_val.removeprefix("mailto:"))
                if norm:
                    add(
                        ContactItem(
                            value=norm[0],
                            type="email",
                            subtype=norm[1],
                            source_url=source_url,
                            found_via="jsonld",
                            snippet=f"JSON-LD email: {norm[0]}",
                            confidence="high",
                        )
                    )
            tel_val = node.get("telephone")
            if isinstance(tel_val, str):
                norm = _normalize_za_phone(tel_val)
                if norm:
                    add(
                        ContactItem(
                            value=norm[0],
                            type="phone",
                            subtype=norm[1],
                            source_url=source_url,
                            found_via="jsonld",
                            snippet=f"JSON-LD telephone: {tel_val}",
                            confidence="high",
                        )
                    )
            same_as = node.get("sameAs")
            if isinstance(same_as, list):
                for s_url in same_as:
                    if isinstance(s_url, str):
                        social = _detect_social(s_url)
                        if social:
                            add(
                                ContactItem(
                                    value=social[0],
                                    type="social",
                                    subtype=social[1],
                                    source_url=source_url,
                                    found_via="jsonld",
                                    snippet=f"JSON-LD sameAs: {social[0]}",
                                    confidence="high",
                                )
                            )

    # 3. Visible text regex fallback for emails & SA phones
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)

    for match in EMAIL_RE.finditer(text):
        norm = _normalize_email(match.group(0))
        if norm:
            start = max(0, match.start() - 40)
            end = min(len(text), match.end() + 40)
            add(
                ContactItem(
                    value=norm[0],
                    type="email",
                    subtype=norm[1],
                    source_url=source_url,
                    found_via="regex",
                    snippet=_clean_snippet(text[start:end]),
                    confidence="medium",
                )
            )

    for match in ZA_PHONE_RE.finditer(text):
        norm = _normalize_za_phone(match.group(0))
        if norm:
            start = max(0, match.start() - 35)
            end = min(len(text), match.end() + 35)
            add(
                ContactItem(
                    value=norm[0],
                    type="phone",
                    subtype=norm[1],
                    source_url=source_url,
                    found_via="regex",
                    snippet=_clean_snippet(text[start:end]),
                    confidence="medium",
                )
            )

    return list(contacts.values())[:50]


def _pick_contact_subpages(root_page: FetchedPage, max_extra: int) -> list[str]:
    parsed_root = urlparse(root_page.final_url)
    root_host = (parsed_root.hostname or "").lower().removeprefix("www.")
    candidates: list[str] = []
    seen = {root_page.final_url.rstrip("/")}

    for link in root_page.links:
        if not link.startswith(("http://", "https://")):
            continue
        p = urlparse(link)
        host = (p.hostname or "").lower().removeprefix("www.")
        if host != root_host:
            continue
        path_lower = p.path.lower()
        clean_link = link.split("#")[0].rstrip("/")
        if clean_link in seen:
            continue
        if any(hint in path_lower for hint in CONTACT_PATH_HINTS):
            seen.add(clean_link)
            candidates.append(link.split("#")[0])
            if len(candidates) >= max_extra:
                break

    # If no explicit /contact link was discovered, probe /contact once
    if not candidates and max_extra > 0:
        fallback = f"{parsed_root.scheme}://{parsed_root.netloc}/contact"
        if fallback.rstrip("/") not in seen:
            candidates.append(fallback)

    return candidates


async def extract_contacts_for_site(
    fetcher: PageFetcher, url: str, max_pages: int = 4
) -> ExtractContactsResponse:
    root = await fetcher.fetch(url)
    domain = (urlparse(root.final_url).hostname or "").lower().removeprefix("www.") or None

    if not root.html or root.status >= 400:
        return ExtractContactsResponse(domain=domain, contacts=[])

    merged: dict[tuple[str, str], ContactItem] = {}
    rank = {"high": 3, "medium": 2, "low": 1}

    def merge_list(items: list[ContactItem]) -> None:
        for item in items:
            key = (item.type, item.value.lower())
            prev = merged.get(key)
            if not prev or rank[item.confidence] > rank[prev.confidence]:
                merged[key] = item

    merge_list(extract_contacts_from_html(root.html, root.final_url))

    extra_urls = _pick_contact_subpages(root, max(0, max_pages - 1))
    for sub_url in extra_urls:
        sub_page = await fetcher.fetch(sub_url)
        if sub_page.html and 200 <= sub_page.status < 400:
            merge_list(extract_contacts_from_html(sub_page.html, sub_page.final_url))

    return ExtractContactsResponse(
        domain=domain,
        contacts=list(merged.values())[:50],
    )
