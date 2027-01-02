"""Tests for source fetchers (mocked HTTP)."""

from unittest.mock import Mock

import pytest
import requests

from sources import fetch_chiletrabajos


def test_chiletrabajos_fetch_basic(mock_session):
    """Test basic Chiletrabajos fetching with mocked HTML."""
    list_html = (
        "<div class=\"job-item\">"
        "<h2 class=\"title\">"
        "<a href=\"/trabajo/ingeniero-junior-mina-12345\">Ingeniero Junior Mina</a>"
        "</h2>"
        "<h3 class=\"meta\">"
        "<a href=\"/empresa/codelco\">Codelco</a>"
        "</h3>"
        "<h3 class=\"meta\">Calama, Antofagasta</h3>"
        "<p class=\"description\">"
        "Se busca ingeniero civil de minas para faena en Calama. Recién titulado."
        "</p>"
        "</div>"
    )
    detail_html = (
        "<script type=\"application/ld+json\">"
        "{\"@type\":\"JobPosting\",\"title\":\"Ingeniero Junior Mina\","
        "\"description\":\"Descripción completa: Ingeniero civil de minas para "
        "faena en Calama. Recién titulado. Requisitos...\","
        "\"hiringOrganization\":{\"@type\":\"Organization\",\"name\":\"Codelco\"},"
        "\"jobLocation\":{\"@type\":\"Place\",\"address\":{"
        "\"addressLocality\":\"Calama\",\"addressRegion\":\"Antofagasta\","
        "\"addressCountry\":\"CL\"}},"
        "\"datePosted\":\"2027-01-15\"}"
        "</script>"
    )

    # Create proper mock responses (Mock(text=..., status_code=...) creates
    # Mock attributes, not values)
    list_resp = Mock()
    list_resp.text = list_html
    list_resp.status_code = 200

    detail_resp = Mock()
    detail_resp.text = detail_html
    detail_resp.status_code = 200

    # Provide enough responses for all queries/pages (4 queries * 1 page = 4)
    # + detail fetch
    call_count = [0]

    def mock_get(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] <= 4:
            return list_resp
        else:
            return detail_resp

    mock_session.get.side_effect = mock_get

    config = {
        "enrich": True,
        "chiletrabajos_max_details": 1,
        "chiletrabajos_pages": 1,
    }
    items = fetch_chiletrabajos(mock_session, set(), config)

    assert len(items) == 1
    item = items[0]
    assert item["source_id"] == "chiletrabajos"
    assert item["title"] == "Ingeniero Junior Mina"
    assert "ingeniero civil de minas" in item["content"].lower()
    assert item["company"] == "Codelco"
    assert "Calama" in item["location"]
    assert item["link"] == "https://www.chiletrabajos.cl/trabajo/ingeniero-junior-mina-12345"


def test_chiletrabajos_fetch_empty(mock_session):
    """Test empty results from Chiletrabajos."""
    resp = Mock(status_code=200, json=lambda: {"data": []}, text="<div></div>")
    mock_session.get.return_value = resp
    items = fetch_chiletrabajos(mock_session, set(), {"enrich": False})
    assert items == []


def test_chiletrabajos_http_error(mock_session):
    """Test HTTP error handling."""
    mock_session.get.return_value = Mock(status_code=500, text="Internal Server Error")
    from sources import SourceError
    with pytest.raises(SourceError, match="HTTP 500"):
        fetch_chiletrabajos(mock_session, set(), {"enrich": False})


def test_chiletrabajos_network_error(mock_session):
    """Test network error handling."""
    mock_session.get.side_effect = requests.RequestException("DNS failed")
    from sources import SourceError
    with pytest.raises(SourceError, match="error de red"):
        fetch_chiletrabajos(mock_session, set(), {"enrich": False})


def test_chiletrabajos_known_ids_filtering(mock_session):
    """Test that known IDs are filtered out."""
    list_html = (
        "<div class=\"job-item\">"
        "<h2 class=\"title\">"
        "<a href=\"/trabajo/ingeniero-junior-mina-12345\">Ingeniero Junior Mina</a>"
        "</h2>"
        "<h3 class=\"meta\">"
        "<a href=\"/empresa/codelco\">Codelco</a>"
        "</h3>"
        "<h3 class=\"meta\">Calama, Antofagasta</h3>"
        "</div>"
    )
    list_resp = Mock()
    list_resp.text = list_html
    list_resp.status_code = 200
    mock_session.get.return_value = list_resp

    # ID is extracted from URL pattern -(\d{5,}) -> 12345
    known_ids = {"12345"}
    config = {"enrich": False, "chiletrabajos_pages": 1}
    items = fetch_chiletrabajos(mock_session, known_ids, config)
    assert len(items) == 0
