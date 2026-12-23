import pytest
from scripts.sync_official_agri_sources import fetch_pdf, fetch_official_html


def test_source_refresh_blocks_non_allowlisted_hosts():
    with pytest.raises(ValueError):
        fetch_pdf("https://example.com/fake.pdf")
    with pytest.raises(ValueError):
        fetch_official_html("https://example.com/fake-page")


def test_source_refresh_requires_https():
    with pytest.raises(ValueError):
        fetch_pdf("http://www.icar.gov.in/test.pdf")
