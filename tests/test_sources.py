"""Tests for source fetchers (mocked HTTP)."""

import pytest
from unittest.mock import Mock
import requests
import json

from sources import fetch_chiletrabajos


def test_chiletrabajos_fetch_basic(mock_session):
    """Test basic Chiletrabajos fetching with mocked HTML."""
    list_html = '''
    <div class="job-item">
        <h2 class="title"><a href="/trabajo/12345">Ingeniero Junior Mina</a></h2>
        <h3 class="meta"><a href="/empresa/codelco">Codelco</a></h3>
        <h3 class="meta">Calama, Antofagasta</h3>
        <p class="description">Se busca ingeniero civil de minas para faena en Calama. Recién titulado.</p>
    </div>
    '''
    detail_html = '''
    <script type="application/ld+json">
    {"@type":"JobPosting","title":"Ingeniero Junior Mina","description":"Descripción completa con requisitos...",
     "hiringOrganization":{"@type":"Organization","name":"Codelco"},
     "jobLocation":{"@type":"Place","address":{"addressLocality":"Calama","addressRegion":"Antofagasta","addressCountry":"CL"}},
     "datePosted":"2027-01-15"}
    </script>
    '''

    mock_session.get.side_effect = [
        Mock(text=list_html, status_code=200),
        Mock(text=detail_html, status_code=200),
    ]

    items = fetch_chiletrabajos(mock_session, set(), {"enrich": True, "chiletrabajos_max_details": 1})

    assert len(items) == 1
    item = items[0]
    assert item["source_id"] == "chiletrabajos"
    assert item["title"] == "Ingeniero Junior Mina"
    assert "ingeniero civil de minas" in item["content"].lower()
    assert item["company"] == "Codelco"
    assert "Calama" in item["location"]
    assert item["link"] == "https://www.chiletrabajos.cl/trabajo/12345"


def test_chiletrabajos_fetch_empty(mock_session):
    """Test empty results from Chiletrabajos."""
    mock_session.get.return_value = Mock(status_code=200, json=lambda: {"data": []}, text="<div></div>")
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
    import requests
    mock_session.get.side_effect = requests.RequestException("DNS failed")
    from sources import SourceError
    with pytest.raises(SourceError, match="error de red"):
        fetch_chiletrabajos(mock_session, set(), {"enrich": False})


def test_chiletrabajos_known_ids_filtering(mock_session):
    """Test that known IDs are filtered out."""
    list_html = '''
    <div class="job-item">
        <h2 class="title"><a href="/trabajo/12345">Ingeniero Junior Mina</a></h2>
        <h3 class="meta"><a href="/empresa/codelco">Codelco</a></h3>
        <h3 class="meta">Calama, Antofagasta</h3>
    </div>
    '''
    mock_session.get.return_value = Mock(text=list_html, status_code=200)

    known_ids = {"12345"}
    items = fetch_chiletrabajos(mock_session, known_ids, {"enrich": False})
    assert len(items) == 0