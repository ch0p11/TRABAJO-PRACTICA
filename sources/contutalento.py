"""Fuente 12: ConTuTalento (WordPress CPT)."""

from __future__ import annotations

from typing import Any, Dict, List, Set

import requests

from sources.base import (
    SourceError,
    _fetch_wp_cpt,
)


def fetch_contutalento(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    return _fetch_wp_cpt(
        sess,
        base_url="https://contutalento.cl",
        rest_base="laboral",
        source_id="contutalento",
        source_name="ConTuTalento",
        known_ids=known_ids,
    )