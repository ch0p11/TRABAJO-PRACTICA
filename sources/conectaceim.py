"""Fuente 13: Conecta CEIM (WordPress CPT)."""

from __future__ import annotations

from typing import Any, Dict, List, Set

import requests

from sources.base import (
    SourceError,
    _fetch_wp_cpt,
)


def fetch_conectaceim(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    return _fetch_wp_cpt(
        sess,
        base_url="https://conecta.ceim.cl",
        rest_base="job-listings",
        source_id="conectaceim",
        source_name="Conecta CEIM",
        known_ids=known_ids,
    )