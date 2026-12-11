import pytest

from app.security import SsrfBlockedError, validate_public_url


@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://localhost:8000/admin",
        "http://127.0.0.1/secret",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "https://user:pass@example.com/",
        "https://example.com:22/",
    ],
)
def test_ssrf_blocks_internal_and_unsafe_urls(blocked_url: str):
    with pytest.raises(SsrfBlockedError):
        validate_public_url(blocked_url, resolve_dns=False)


def test_ssrf_allows_public_https_url():
    assert validate_public_url("https://centurionsolar.co.za/contact", resolve_dns=False) == (
        "https://centurionsolar.co.za/contact"
    )
