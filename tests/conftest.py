"""Shared test fixtures and configuration."""

from unittest.mock import Mock

import pytest
import requests


@pytest.fixture
def mock_session():
    """Mock requests.Session for testing sources."""
    return Mock(spec=requests.Session)


@pytest.fixture
def sample_jobposting_ld():
    """Sample JSON-LD JobPosting for testing detail parsing."""
    return {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": "Ingeniero Junior Mina",
        "description": "Se busca ingeniero civil de minas para faena...",
        "hiringOrganization": {"@type": "Organization", "name": "Codelco"},
        "jobLocation": {
            "@type": "Place",
            "address": {
                "addressLocality": "Calama",
                "addressRegion": "Antofagasta",
                "addressCountry": "CL"
            }
        },
        "datePosted": "2027-01-15",
    }


@pytest.fixture
def sample_post_minimal():
    """Minimal job post for classifier testing."""
    return {
        "title": "Ingeniero Junior Mina",
        "company": "Codelco",
        "content": "Se busca ingeniero civil de minas para faena en Calama...",
        "is_listing": True,
    }
