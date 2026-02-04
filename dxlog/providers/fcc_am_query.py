from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
import yaml


# Your current proven URL (list=4 => pipe-delimited text list)
DEFAULT_FCC_AMQ_URL = (
    "https://transition.fcc.gov/fcc-bin/amq?"
    "call=&filenumber=&state=&city=&freq=530&fre2=1700&type=0&facid=&class=&hours=&list=4&"
    "ThisTab=Results+to+This+Page%2FTab&dist=&dlat2=&mlat2=&slat2=&NS=N&dlon2=&mlon2=&slon2=&EW=W&size=9"
)


@dataclass(frozen=True)
class UpdateResult:
    cache_path: Path
    records: int
    fetched: bool
    source_url: str


def _station_cache_path(cache_dir: Path) -> Path:
    return cache_dir / "stations_us.yaml"


def _is_fresh(path: Path, max_age_days: int) -> bool:
    if not path.exists():
        return False
    mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return (datetime.now(tz=timezone.utc) - mtime) < timedelta(days=max_age_days)


def _split_pipe_line(line: str) -> List[str]:
    """
    FCC pipe-delimited lines often look like:
    |FIELD|FIELD|...|
    """
    s = line.strip()
    if not s.startswith("|"):
        return []
    parts = s.split("|")
    # parts[0] and parts[-1] are empty if line begins/ends with '|'
    core = parts[1:-1]
    return [p.strip() for p in core]


def _parse_frequency_khz(field: str) -> Optional[int]:
    # e.g. "530   kHz"
    m = re.search(r"(\d+)", field)
    return int(m.group(1)) if m else None


def _parse_power_w(field: str) -> Optional[int]:
    # e.g. "0.25   kW" or "1.0    kW"
    s = field.strip()
    if not s:
        return None
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([kKmMwW]{1,2})", s)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    if unit == "kw":
        return int(round(val * 1000.0))
    if unit == "w":
        return int(round(val))
    # Fallback: treat unknown as watts
    return int(round(val))


def _dms_to_decimal(hemi: str, deg: str, mins: str, secs: str) -> Optional[float]:
    try:
        d = float(deg)
        m = float(mins)
        s = float(secs)
        dec = d + (m / 60.0) + (s / 3600.0)
        h = hemi.upper()
        if h in ("S", "W"):
            dec = -dec
        return dec
    except Exception:
        return None


def _find_lat_hemi_idx(fields: List[str]) -> Optional[int]:
    for i, f in enumerate(fields):
        if f in ("N", "S"):
            return i
    return None


def _best_effort_power_field(fields: List[str]) -> Optional[str]:
    # Power appears after file number; easiest is to find the first field containing 'kW' or 'W'
    for f in fields:
        if "kw" in f.lower() or re.search(r"\b\d+(\.\d+)?\s*w\b", f.lower()):
            return f
    return None


def _parse_record(fields: List[str]) -> Optional[Dict[str, Any]]:
    """
    Parses a single FCC pipe-delimited record into a normalized dict.
    Uses the FCC key for list output as guidance, but relies on markers
    like the N/S latitude hemisphere to locate the coordinate block robustly.
    """
    if len(fields) < 20:
        return None

    callsign = fields[0]
    freq_khz = _parse_frequency_khz(fields[1])
    if freq_khz is None:
        return None

    service = fields[2]  # "AM"
    # Hours code/text are typically around fields[4..6], but can be messy; capture best-effort:
    hours_code = None
    hours_text = None
    if len(fields) > 6:
        # Common: fields[4]=UNL/DAY/NIG?, fields[5]=Unlimited/Daytime/Nighttime (or swapped)
        # Sample shows: blank, UNL, Unlimited -> so take first tokenish among [4,5], then description [5,6]
        cand_codes = [fields[4], fields[5]]
        for c in cand_codes:
            if c in ("UNL", "DAY", "NIGHT", "NIG"):
                hours_code = c
                break
        # description tends to be the next field that is non-empty and not a class code
        for c in (fields[5], fields[6]):
            if c and c not in ("A", "B", "C", "D") and c not in ("UNL", "DAY", "NIGHT", "NIG"):
                hours_text = c
                break

    station_class = fields[6] if len(fields) > 6 else None  # domestic class in many cases
    status = fields[8] if len(fields) > 8 else None         # e.g., CP/LIC/STA as present

    city = fields[9] if len(fields) > 9 else ""
    state = fields[10] if len(fields) > 10 else ""
    country = fields[11] if len(fields) > 11 else ""

    # Power field: best-effort find
    power_field = _best_effort_power_field(fields)
    power_w = _parse_power_w(power_field) if power_field else None

    # Coordinates block: locate by 'N'/'S'
    lat_i = _find_lat_hemi_idx(fields)
    if lat_i is None or lat_i + 8 >= len(fields):
        return None

    facility_id_field = fields[lat_i - 1] if lat_i - 1 >= 0 else None
    facility_id = int(facility_id_field) if facility_id_field and facility_id_field.isdigit() else None

    lat_hemi = fields[lat_i]
    lat_deg, lat_min, lat_sec = fields[lat_i + 1], fields[lat_i + 2], fields[lat_i + 3]
    lon_hemi = fields[lat_i + 4]
    lon_deg, lon_min, lon_sec = fields[lat_i + 5], fields[lat_i + 6], fields[lat_i + 7]

    lat = _dms_to_decimal(lat_hemi, lat_deg, lat_min, lat_sec)
    lon = _dms_to_decimal(lon_hemi, lon_deg, lon_min, lon_sec)
    if lat is None or lon is None:
        return None

    return {
        "callsign": callsign,
        "frequency_khz": freq_khz,
        "service": service,
        "hours_code": hours_code,
        "hours_text": hours_text,
        "station_class": station_class.strip() if station_class else None,
        "status": status.strip() if status else None,
        "city": city.strip(),
        "state": state.strip(),
        "country": country.strip(),
        "facility_id": facility_id,
        "lat": lat,
        "lon": lon,
        "power_w": power_w,
    }


def _merge_records(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Merge multiple lines for the same facility+frequency into one station entry.
    - DAY sets power_day_w
    - NIGHT/NIG sets power_night_w
    - UNL sets both (if not already set)
    If hours are missing, store as day power as a fallback.
    """
    merged: Dict[Tuple[Optional[int], int, str], Dict[str, Any]] = {}

    for r in records:
        key = (r.get("facility_id"), int(r["frequency_khz"]), r.get("callsign", ""))
        m = merged.get(key)
        if m is None:
            m = {
                "frequency_khz": int(r["frequency_khz"]),
                "callsign": r.get("callsign", ""),
                "city": r.get("city", ""),
                "state": r.get("state", ""),
                "country": r.get("country", ""),
                "lat": float(r["lat"]),
                "lon": float(r["lon"]),
                "facility_id": r.get("facility_id"),
                "status": r.get("status"),
                "station_class": r.get("station_class"),
                "power_day_w": None,
                "power_night_w": None,
            }
            merged[key] = m

        hours = (r.get("hours_code") or "").upper()
        pw = r.get("power_w")

        if pw is not None:
            if hours == "DAY":
                m["power_day_w"] = int(pw)
            elif hours in ("NIGHT", "NIG"):
                m["power_night_w"] = int(pw)
            elif hours == "UNL":
                # Unlimited: treat as both
                if m["power_day_w"] is None:
                    m["power_day_w"] = int(pw)
                if m["power_night_w"] is None:
                    m["power_night_w"] = int(pw)
            else:
                # Unknown: best-effort store as day if empty
                if m["power_day_w"] is None:
                    m["power_day_w"] = int(pw)

    return list(merged.values())


def update_station_cache(
    cache_dir: Path,
    force: bool = False,
    max_age_days: int = 14,
    url: str = DEFAULT_FCC_AMQ_URL,
    timeout_s: int = 25,
) -> UpdateResult:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = _station_cache_path(cache_dir)

    if not force and _is_fresh(cache_path, max_age_days):
        data = yaml.safe_load(cache_path.read_text(encoding="utf-8")) or {}
        n = len(data.get("stations", []))
        return UpdateResult(cache_path=cache_path, records=n, fetched=False, source_url=str(url))

    headers = {
        "User-Agent": "swl/0.1 (station cache builder)",
        "Accept": "text/plain,*/*",
    }
    resp = requests.get(url, headers=headers, timeout=timeout_s)
    resp.raise_for_status()

    lines = resp.text.splitlines()
    parsed: List[Dict[str, Any]] = []
    for line in lines:
        fields = _split_pipe_line(line)
        if not fields:
            continue
        rec = _parse_record(fields)
        if rec:
            parsed.append(rec)

    stations = _merge_records(parsed)

    payload = {
        "meta": {
            "source": "FCC AM Query list=4 (pipe-delimited)",
            "source_url": url,
            "fetched_utc": datetime.now(tz=timezone.utc).isoformat().replace("+00:00", "Z"),
            "records_raw": len(parsed),
            "records_merged": len(stations),
        },
        "stations": stations,
    }
    cache_path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")

    return UpdateResult(cache_path=cache_path, records=len(stations), fetched=True, source_url=str(url))

