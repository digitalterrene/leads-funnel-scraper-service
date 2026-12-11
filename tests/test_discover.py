from app.discover import parse_yellosa_listings_html

SAMPLE_YELLOSA_HTML = """
<div class="company">
  <h3><a href="/company/12345/waterkloof-plumbing">Waterkloof Emergency Plumbing</a></h3>
  <div class="address">12 Waterkloof Rd, Waterkloof, Pretoria</div>
  <div class="phone">082 441 7788</div>
  <a href="https://www.facebook.com/waterkloofplumbing">Facebook</a>
  <span class="rate">4.7</span>
</div>
<div class="company">
  <h3><a href="/company/67890/centurion-solar">Centurion Solar &amp; Backup Power</a></h3>
  <div class="address">45 Lenchen Ave, Centurion</div>
  <a href="tel:+27126543210">012 654 3210</a>
  <a href="https://centurionsolar.co.za">Website</a>
</div>
"""


def test_parses_yellosa_company_cards():
    listings = parse_yellosa_listings_html(
        SAMPLE_YELLOSA_HTML,
        search_url="https://www.yellosa.co.za/category/plumbers/city:pretoria",
        niche="plumbers",
        area="Pretoria",
        limit=10,
    )
    assert len(listings) == 2

    first = listings[0]
    assert first.name == "Waterkloof Emergency Plumbing"
    assert first.phone == "082 441 7788"
    assert first.website is None
    assert first.socialUrls == ["https://www.facebook.com/waterkloofplumbing"]
    assert first.rating == 4.7
    assert first.source == "yellosa"
    assert first.sourceUrl == "https://www.yellosa.co.za/company/12345/waterkloof-plumbing"

    second = listings[1]
    assert second.name == "Centurion Solar & Backup Power"
    assert second.website == "https://centurionsolar.co.za"
    assert second.phone == "+27126543210"


def test_returns_empty_list_on_unrecognized_html():
    listings = parse_yellosa_listings_html(
        "<html><body><h1>No results</h1></body></html>",
        search_url="https://www.yellosa.co.za/search?what=plumbers",
        niche="plumbers",
        area="Pretoria",
    )
    assert listings == []
