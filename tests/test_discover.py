from app.discover import parse_generic_directory_html, parse_yellosa_listings_html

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

SAMPLE_JSONLD_DIRECTORY_HTML = """
<html>
  <head>
    <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "itemListElement": [
          {
            "@type": "ListItem",
            "position": 1,
            "item": {
              "@type": "Plumber",
              "name": "Menlyn Rapid Plumbers",
              "url": "https://www.snupit.co.za/pretoria/menlyn-rapid-plumbers",
              "telephone": "083 221 4455",
              "email": "info@menlynplumbers.co.za",
              "sameAs": ["https://www.facebook.com/menlynrapidplumbers"],
              "address": {
                "@type": "PostalAddress",
                "streetAddress": "88 Lois Ave",
                "addressLocality": "Menlyn"
              },
              "aggregateRating": { "ratingValue": 4.9, "reviewCount": 32 }
            }
          }
        ]
      }
    </script>
  </head>
  <body><h1>Plumbers in Pretoria</h1></body>
</html>
"""

SAMPLE_MICRODATA_DIRECTORY_HTML = """
<html>
  <body>
    <div itemscope itemtype="https://schema.org/LocalBusiness">
      <a href="/listing/hatfield-electric" itemprop="name">Hatfield Electrical Contractors</a>
      <span itemprop="telephone">012 362 9001</span>
      <span itemprop="streetAddress">101 Burnett St, Hatfield, Pretoria</span>
      <a href="https://hatfieldelectrical.co.za">Visit Website</a>
    </div>
  </body>
</html>
"""

SAMPLE_ARBITRARY_PROVIDER_DIRECTORY_HTML = """
<html>
  <body>
    <nav><a href="/home">Home</a><a href="/login">Login</a></nav>
    <main>
      <article class="provider-card">
        <h3><a href="/providers/brooklyn-catering">Brooklyn Event Catering</a></h3>
        <p class="location">Brooklyn, Pretoria</p>
        <p>Call 072 889 1122 or email bookings@brooklyncatering.co.za</p>
        <a href="https://www.instagram.com/brooklyncateringza">Instagram</a>
      </article>
      <article class="provider-card">
        <h3><a href="/providers/irene-solar">Irene Backup Power Solutions</a></h3>
        <p class="address">Irene, Centurion</p>
        <a href="tel:+27126671234">012 667 1234</a>
        <a href="https://irenepower.co.za">Website</a>
      </article>
    </main>
    <footer><a href="/privacy">Privacy Policy</a></footer>
  </body>
</html>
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


def test_universal_parser_extracts_jsonld_directory():
    listings = parse_generic_directory_html(
        SAMPLE_JSONLD_DIRECTORY_HTML,
        search_url="https://www.snupit.co.za/pretoria/plumbers",
        niche="plumbers",
        area="Pretoria",
    )
    assert len(listings) == 1
    item = listings[0]
    assert item.name == "Menlyn Rapid Plumbers"
    assert item.phone == "083 221 4455"
    assert item.email == "info@menlynplumbers.co.za"
    assert item.rating == 4.9
    assert item.reviewCount == 32
    assert item.socialUrls == ["https://www.facebook.com/menlynrapidplumbers"]
    assert item.source == "snupit.co.za"


def test_universal_parser_extracts_microdata_directory():
    listings = parse_generic_directory_html(
        SAMPLE_MICRODATA_DIRECTORY_HTML,
        search_url="https://www.brabys.com/pretoria/electricians",
        niche="electricians",
        area="Pretoria",
    )
    assert len(listings) == 1
    item = listings[0]
    assert item.name == "Hatfield Electrical Contractors"
    assert item.phone == "012 362 9001"
    assert item.website == "https://hatfieldelectrical.co.za"
    assert item.source == "brabys.com"


def test_universal_parser_extracts_arbitrary_provider_directory_cards():
    listings = parse_generic_directory_html(
        SAMPLE_ARBITRARY_PROVIDER_DIRECTORY_HTML,
        search_url="https://sa-service-providers.co.za/pretoria",
        niche="catering",
        area="Pretoria",
    )
    assert len(listings) == 2
    by_name = {l.name: l for l in listings}
    assert "Brooklyn Event Catering" in by_name
    assert by_name["Brooklyn Event Catering"].email == "bookings@brooklyncatering.co.za"
    assert by_name["Brooklyn Event Catering"].phone == "072 889 1122"
    assert by_name["Brooklyn Event Catering"].socialUrls == [
        "https://www.instagram.com/brooklyncateringza"
    ]
    assert by_name["Irene Backup Power Solutions"].website == "https://irenepower.co.za"


def test_returns_empty_list_on_unrecognized_html():
    listings = parse_yellosa_listings_html(
        "<html><body><h1>No results</h1></body></html>",
        search_url="https://www.yellosa.co.za/search?what=plumbers",
        niche="plumbers",
        area="Pretoria",
    )
    assert listings == []
