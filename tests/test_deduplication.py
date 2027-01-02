"""Tests for deduplication utilities."""

from monitor import alert_fingerprint_keys, canonical_url


class TestCanonicalUrl:
    """Tests for URL canonicalization."""

    def test_strips_www(self):
        assert canonical_url("https://www.ejemplo.cl/oferta/") == "https://ejemplo.cl/oferta"

    def test_strips_trailing_slash(self):
        assert canonical_url("https://ejemplo.cl/oferta/") == "https://ejemplo.cl/oferta"

    def test_normalizes_scheme_and_host(self):
        assert canonical_url("HTTP://WWW.EJEMPLO.CL/OFERTA") == "https://ejemplo.cl/oferta"

    def test_preserves_path(self):
        assert canonical_url("https://ejemplo.cl/oferta/123") == "https://ejemplo.cl/oferta/123"

    def test_removes_query_and_fragment(self):
        assert canonical_url("https://ejemplo.cl/oferta/123?foo=bar#section") == "https://ejemplo.cl/oferta/123"

    def test_empty_url_returns_empty(self):
        assert canonical_url("") == ""
        assert canonical_url(None) == ""

    def test_invalid_url_returns_empty(self):
        assert canonical_url("no-es-url") == ""
        assert canonical_url("ftp://ejemplo.cl") == ""


class TestAlertFingerprintKeys:
    """Tests for cross-source alert deduplication."""

    def test_same_url_generates_same_fingerprint(self):
        item1 = {
            "title": "Ingeniero Junior",
            "company": "Codelco",
            "location": "Calama",
            "link": "https://ejemplo.cl/1",
        }
        item2 = {
            "title": "Ingeniero Junior",
            "company": "Codelco",
            "location": "Antofagasta",
            "link": "https://otro.cl/2",
        }
        # Same title + company = same fingerprint (cross-source dedup)
        keys1 = alert_fingerprint_keys(item1)
        keys2 = alert_fingerprint_keys(item2)
        assert any(k in keys2 for k in keys1 if k.startswith("t:"))

    def test_same_company_title_generates_same_fingerprint(self):
        item1 = {
            "title": "Ingeniero Junior Mina",
            "company": "Codelco",
            "location": "Calama",
            "link": "https://ejemplo.cl/1",
        }
        item2 = {
            "title": "Ingeniero Junior Mina",
            "company": "Codelco",
            "location": "Antofagasta",
            "link": "https://otro.cl/2",
        }
        keys1 = alert_fingerprint_keys(item1)
        keys2 = alert_fingerprint_keys(item2)
        common = set(keys1) & set(keys2)
        assert any(k.startswith("t:") for k in common)

    def test_generic_company_not_used_for_fingerprint(self):
        """Generic company names should not generate title+company fingerprints."""
        item = {
            "title": "Ingeniero Junior",
            "company": "Confidencial",
            "location": "Calama",
            "link": "https://ejemplo.cl/1",
        }
        keys = alert_fingerprint_keys(item)
        # Should only have URL-based fingerprint
        assert all(k.startswith("u:") for k in keys)

    def test_different_companies_different_fingerprints(self):
        item1 = {
            "title": "Ingeniero Junior",
            "company": "Codelco",
            "location": "Calama",
            "link": "https://ejemplo.cl/1",
        }
        item2 = {
            "title": "Ingeniero Junior",
            "company": "BHP",
            "location": "Calama",
            "link": "https://ejemplo.cl/2",
        }
        keys1 = alert_fingerprint_keys(item1)
        keys2 = alert_fingerprint_keys(item2)
        common = set(keys1) & set(keys2)
        assert not any(k.startswith("t:") for k in common)

    def test_url_fingerprint_consistency(self):
        """Same canonical URL should generate same fingerprint."""
        item1 = {
            "title": "A",
            "company": "X",
            "location": "L",
            "link": "https://www.ejemplo.cl/oferta/123",
        }
        item2 = {
            "title": "B",
            "company": "Y",
            "location": "M",
            "link": "http://ejemplo.cl/oferta/123/",
        }
        keys1 = alert_fingerprint_keys(item1)
        keys2 = alert_fingerprint_keys(item2)
        common = set(keys1) & set(keys2)
        assert any(k.startswith("u:") for k in common)
