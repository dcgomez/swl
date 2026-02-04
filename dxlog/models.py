from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Station:
    frequency_khz: int
    callsign: str
    city: str
    state: str
    country: str
    lat: float
    lon: float
    facility_id: Optional[int] = None
    status: Optional[str] = None           # e.g., LIC, CP, STA (as present)
    power_day_w: Optional[int] = None
    power_night_w: Optional[int] = None
    station_class: Optional[str] = None    # domestic class where available

@dataclass(frozen=True)
class Candidate:
    station: Station
    dist_km: float
    bearing_deg: float
    score: float

