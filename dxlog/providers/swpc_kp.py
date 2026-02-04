from __future__ import annotations

from typing import Any, Dict, Optional

import requests


def fetch_kp_snapshot(timeout_s: int = 8) -> Optional[Dict[str, Any]]:
    """
    Best-effort: fetch latest planetary K-index from SWPC JSON product.
    """
    try:
        url = "https://services.swpc.noaa.gov/json/planetary_k_index_1m.json"
        r = requests.get(url, timeout=timeout_s)
        r.raise_for_status()
        rows = r.json()
        if not rows:
            return None
        latest = rows[-1]
        # keys vary slightly by product; keep generic
        return {"source": "services.swpc.noaa.gov", "kp": latest.get("kp_index"), "time_tag": latest.get("time_tag")}
    except Exception:
        return None

