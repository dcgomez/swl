from __future__ import annotations

from typing import Any, Dict, Optional

import requests


def fetch_nws_snapshot(lat: float, lon: float, timeout_s: int = 8) -> Optional[Dict[str, Any]]:
    """
    Best-effort snapshot using api.weather.gov points -> station obs.
    Returns a small dict or None.
    """
    try:
        headers = {"User-Agent": "swl/0.1 (dx logging)", "Accept": "application/geo+json"}
        p = requests.get(f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}", headers=headers, timeout=timeout_s)
        p.raise_for_status()
        points = p.json()
        obs_url = points["properties"]["observationStations"]
        s = requests.get(obs_url, headers=headers, timeout=timeout_s)
        s.raise_for_status()
        stations = s.json()
        first_station = stations["features"][0]["id"]
        o = requests.get(f"{first_station}/observations/latest", headers=headers, timeout=timeout_s)
        o.raise_for_status()
        obs = o.json()["properties"]

        def _v(x):
            return None if x is None else x.get("value")

        return {
            "source": "api.weather.gov",
            "station": obs.get("station"),
            "timestamp": obs.get("timestamp"),
            "temp_c": _v(obs.get("temperature")),
            "wind_m_s": _v(obs.get("windSpeed")),
            "wind_dir_deg": _v(obs.get("windDirection")),
            "humidity_pct": _v(obs.get("relativeHumidity")),
            "pressure_pa": _v(obs.get("barometricPressure")),
            "text": obs.get("textDescription"),
        }
    except Exception:
        return None

