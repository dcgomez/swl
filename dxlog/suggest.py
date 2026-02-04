from __future__ import annotations

import datetime as dt
from typing import Iterable, List, Literal

from dateutil.tz import tzlocal
from astral import LocationInfo
from astral.sun import sun

from dxlog.geo import haversine_km, initial_bearing_deg
from dxlog.models import Candidate, Station


def _score(dist_km: float, power_w: int | None) -> float:
    """
    Base scoring heuristic.

    - Distance dominates (inverse power law).
    - Higher power gives a modest boost.
    """
    d = max(dist_km, 1.0)
    base = 1.0 / (d ** 0.85)
    if power_w is None or power_w <= 0:
        return base
    return base * (1.0 + min(1.5, (power_w ** 0.5) / 100.0))


def _is_night_auto(lat: float, lon: float) -> bool:
    """
    Determine night/day using local sunrise and sunset.

    Night is defined as:
        sunset + 30 minutes  →  sunrise - 30 minutes

    This avoids twilight ambiguity and matches MW DX reality better
    than fixed clock times.
    """
    tz = tzlocal()
    now = dt.datetime.now(tz)

    loc = LocationInfo(latitude=lat, longitude=lon)
    s = sun(loc.observer, date=now.date(), tzinfo=tz)

    sunset = s["sunset"] + dt.timedelta(minutes=30)
    sunrise = s["sunrise"] - dt.timedelta(minutes=30)

    # If current time is after adjusted sunset OR before adjusted sunrise → night
    return now >= sunset or now <= sunrise


def suggest_for_frequency(
    stations: Iterable[Station],
    freq_khz: int,
    qth_lat: float,
    qth_lon: float,
    limit: int = 10,
    when: Literal["auto", "day", "night"] = "auto",
    night_missing_penalty: float = 0.05,
) -> List[Candidate]:
    """
    Return ranked candidate stations for a given frequency.

    Parameters:
    - when="auto": infer night/day from sunrise/sunset
    - when="night": force night behavior
    - when="day": force day behavior

    Stations without night power are heavily penalized at night
    rather than removed entirely.
    """
    matches = [s for s in stations if s.frequency_khz == freq_khz]
    out: List[Candidate] = []

    if when == "auto":
        is_night = _is_night_auto(qth_lat, qth_lon)
    elif when == "night":
        is_night = True
    else:
        is_night = False

    for s in matches:
        dist = haversine_km(qth_lat, qth_lon, s.lat, s.lon)
        bearing = initial_bearing_deg(qth_lat, qth_lon, s.lat, s.lon)

        if is_night:
            pw = s.power_night_w if s.power_night_w is not None else s.power_day_w
            score = _score(dist, pw)
            if s.power_night_w is None:
                # Daytimer or unknown night facility → strongly de-prioritize
                score *= float(night_missing_penalty)
        else:
            pw = s.power_day_w if s.power_day_w is not None else s.power_night_w
            score = _score(dist, pw)

        out.append(
            Candidate(
                station=s,
                dist_km=dist,
                bearing_deg=bearing,
                score=score,
            )
        )

    out.sort(key=lambda c: c.score, reverse=True)
    return out[: max(1, limit)]

