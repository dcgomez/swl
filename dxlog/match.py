from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

import yaml

from dxlog.geo import haversine_km, initial_bearing_deg
from dxlog.models import Station


@dataclass(frozen=True)
class MatchResult:
    station: Station
    dist_km: float
    bearing_deg: float


class MatchError(RuntimeError):
    pass


def _load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def _split_front_matter(md: str) -> tuple[dict[str, Any], str, bool]:
    """
    Returns (front_matter_dict, body_text, had_front_matter).

    Expects YAML front matter at top of file:

    ---
    key: value
    ---
    body...
    """
    lines = md.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, md, False

    # find terminating '---'
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        # malformed; treat as no front matter
        return {}, md, False

    fm_text = "".join(lines[1:end_idx])
    body = "".join(lines[end_idx + 1 :])
    fm = yaml.safe_load(fm_text) or {}
    if not isinstance(fm, dict):
        fm = {}
    return fm, body, True


def _compose_front_matter(fm: dict[str, Any], body: str) -> str:
    dumped = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True)
    return "---\n" + dumped + "---\n" + body.lstrip("\n")


def _normalize_callsign(s: str) -> str:
    return s.strip().upper()


def resolve_station(
    stations: Iterable[Station],
    callsign: str,
    freq_khz: Optional[int],
    qth_lat: float,
    qth_lon: float,
) -> MatchResult:
    """
    Resolve callsign (+ optional frequency) to a single best station.
    If multiple matches remain, choose the closest to QTH.
    """
    cs = _normalize_callsign(callsign)
    matches = [st for st in stations if (st.callsign or "").strip().upper() == cs]
    if freq_khz is not None:
        matches = [st for st in matches if st.frequency_khz == int(freq_khz)]

    if not matches:
        raise MatchError(
            f"No station found in cache for callsign={cs!r} freq_khz={freq_khz!r}"
        )

    best: Optional[MatchResult] = None
    for st in matches:
        dist = haversine_km(qth_lat, qth_lon, st.lat, st.lon)
        bearing = initial_bearing_deg(qth_lat, qth_lon, st.lat, st.lon)
        mr = MatchResult(station=st, dist_km=dist, bearing_deg=bearing)
        if best is None or mr.dist_km < best.dist_km:
            best = mr

    assert best is not None
    return best


def apply_match_to_log_file(
    log_path: Path,
    match: MatchResult,
    force: bool = False,
) -> None:
    """
    Update (or set) the top-level 'match:' field in YAML front matter.
    Leaves everything else unchanged.
    """
    md = _load_text(log_path)
    fm, body, had = _split_front_matter(md)
    if not had:
        raise MatchError(f"{log_path} does not have YAML front matter")

    if fm.get("match") is not None and not force:
        raise MatchError("Log already has match; use --force to overwrite")

    st = match.station
    fm["match"] = {
        "callsign": st.callsign,
        "facility_id": st.facility_id,
        "frequency_khz": st.frequency_khz,
        "city": st.city,
        "state": st.state,
        "country": getattr(st, "country", None),
        "dist_km": round(match.dist_km, 1),
        "bearing_deg": round(match.bearing_deg, 0),
        "power_day_w": st.power_day_w,
        "power_night_w": st.power_night_w,
    }

    out = _compose_front_matter(fm, body)
    _write_text(log_path, out)


def match_log_file(
    log_path: Path,
    stations: Iterable[Station],
    callsign: str,
    freq_khz: Optional[int],
    qth_lat: float,
    qth_lon: float,
    force: bool = False,
) -> MatchResult:
    """
    High-level helper used by both CLI command and log --match.
    """
    result = resolve_station(
        stations, callsign=callsign, freq_khz=freq_khz, qth_lat=qth_lat, qth_lon=qth_lon
    )
    apply_match_to_log_file(log_path, result, force=force)
    return result

