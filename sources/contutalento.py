"""Fuente 12: ConTuTalento (WordPress CPT)."""

from __future__ import annotations

from typing import Any

import requests

from sources.base import (
    _fetch_wp_cpt,
)


def fetch_contutalento(
    sess: requests.Session, known_ids: set[str], config: dict[str, Any]
) -> list[dict[str, Any]]:
    return _fetch_wp_cpt(
        sess,
        base_url="https://contutalento.cl",
        rest_base="laboral",
        source_id="contutalento",
        source_name="ConTuTalento",
        known_ids=known_ids,
    )
