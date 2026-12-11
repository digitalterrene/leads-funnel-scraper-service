from app.contacts import extract_contacts_from_html

SAMPLE_HTML = """
<!doctype html>
<html>
  <head>
    <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "LocalBusiness",
        "name": "Centurion Solar & Backup Power",
        "email": "quotes@centurionsolar.co.za",
        "telephone": "+27 12 654 3210",
        "sameAs": ["https://www.facebook.com/centurionsolarza"]
      }
    </script>
  </head>
  <body>
    <h1>Centurion Solar</h1>
    <p>Call us on <a href="tel:0824417788">082 441 7788</a> or email
       <a href="mailto:info@centurionsolar.co.za">info@centurionsolar.co.za</a>.</p>
    <p>Ignore junk: noreply@centurionsolar.co.za and logo@2x.png and test@example.com</p>
    <a href="https://instagram.com/centurionsolar">Instagram</a>
  </body>
</html>
"""


def test_extracts_mailto_tel_jsonld_and_socials_while_filtering_junk():
    contacts = extract_contacts_from_html(SAMPLE_HTML, "https://centurionsolar.co.za/contact")
    by_val = {c.value: c for c in contacts}

    assert "info@centurionsolar.co.za" in by_val
    assert by_val["info@centurionsolar.co.za"].found_via == "mailto"
    assert by_val["info@centurionsolar.co.za"].subtype == "role"

    assert "quotes@centurionsolar.co.za" in by_val
    assert by_val["quotes@centurionsolar.co.za"].found_via == "jsonld"

    assert "+27824417788" in by_val
    assert by_val["+27824417788"].subtype == "mobile"

    assert "+27126543210" in by_val
    assert by_val["+27126543210"].subtype == "landline"

    assert "https://www.facebook.com/centurionsolarza" in by_val
    assert "https://instagram.com/centurionsolar" in by_val

    # Junk emails filtered out
    assert "noreply@centurionsolar.co.za" not in by_val
    assert "test@example.com" not in by_val
