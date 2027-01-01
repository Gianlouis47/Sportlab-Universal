"""Lectura de APIs publicas en JSON, con reintentos."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request


def get_json(url: str, tries: int = 4) -> dict:
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=60) as answer:
                return json.load(answer)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise AssertionError("inalcanzable")
