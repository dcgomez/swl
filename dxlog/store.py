from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

import yaml
from dateutil import parser as dtparser
from dateutil.tz import tzlocal, UTC

from dxlog.models import Station
from dxlog.suggest import suggest_for_frequency
from dxlog.providers.nws_weather import fetch_nws_snapshot
from dxlog.providers.swpc_kp import fetch_kp_snapshot


@dataclass(frozen=True)
class Paths:
    log_dir: Path
    cache_dir: Path


def default_paths_from_config(cfg) -> Paths:
    return Paths(log_dir=cfg.paths.log_dir, cache_dir=cfg.paths.cache_dir)


def ensure_dirs(paths: Paths) -> None:
    paths.log_dir.mkdir(parents=True, exist_ok=True)
    paths.cache_dir.mkdir(parents=True, exist_ok=True)


def station_cache_path(cache_dir: Path) -> Path:
    return cache_dir / "stations_us.yaml"


def load_station_cache(cache_dir: Path) -> list[Station]:
    p = station_cache_path(cache_dir)
    if not p.exists():
        return []
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    rows = data.get("stations", [])
    out: list[Station] = []
    for r in rows:
        out.append(
            Station(
                frequency_khz=int(r["frequency_khz"]),
                callsign=str(r["callsign"]),
                city=str(r["city"]),
                state=str(r["state"]),
                country=str(r.get("country", "")),
                lat=float(r["lat"]),
                lon=float(r["lon"]),
                facility_id=int(r["facility_id"]) if r.get("facility_id") is not None else None,
                status=str(r["status"]) if r.get("status") else None,
                power_day_w=int(r["power_day_w"]) if r.get("power_day_w") is not None else None,
                power_night_w=int(r["power_night_w"]) if r.get("power_night_w") is not None else None,
                station_class=str(r["station_class"]) if r.get("station_class") else None,
            )
        )
    return out


def _make_timestamp(at: Optional[str], at_is_utc: bool) -> tuple[str, str]:
    """
    Returns (ts_utc_iso, ts_local_iso).
    """
    if at is None:
        # now
        import datetime as dt

        now_local = dt.datetime.now(tzlocal())
        now_utc = now_local.astimezone(UTC)
        return now_utc.isoformat().replace("+00:00", "Z"), now_local.isoformat()

    parsed = dtparser.parse(at)
    if parsed.tzinfo is None:
        # naive
        if at_is_utc:
            parsed = parsed.replace(tzinfo=UTC)
        else:
            parsed = parsed.replace(tzinfo=tzlocal())

    ts_utc = parsed.astimezone(UTC)
    ts_local = parsed.astimezone(tzlocal())
    return ts_utc.isoformat().replace("+00:00", "Z"), ts_local.isoformat()


def _log_filename(ts_utc_iso: str, freq_khz: int) -> str:
    # 2026-02-01T02:35:12Z -> 2026-02-01_023512Z_760kHz.md
    date_part = ts_utc_iso[0:10]
    time_part = ts_utc_iso[11:19].replace(":", "")
    return f"{date_part}_{time_part}Z_{freq_khz}kHz.md"


def write_log_entry_md(
    log_dir: Path,
    cache_dir: Path,
    stations: Iterable[Station],
    freq_khz: int,
    qth_name: str,
    qth_lat: float,
    qth_lon: float,
    at: Optional[str],
    at_is_utc: bool,
    tags: list[str],
    note: Optional[str],
    include_conditions: bool,
    editor: Optional[str] = None,
) -> Path:
    ts_utc, ts_local = _make_timestamp(at, at_is_utc)

    # Put logs in yyyy/yyyy-mm/ by UTC date
    yyyy = ts_utc[0:4]
    yyyymm = ts_utc[0:7]
    out_dir = log_dir / yyyy / yyyymm
    out_dir.mkdir(parents=True, exist_ok=True)

    fname = _log_filename(ts_utc, freq_khz)
    path = out_dir / fname

    candidates = suggest_for_frequency(
        stations, freq_khz, qth_lat=qth_lat, qth_lon=qth_lon, limit=10
    )

    conditions = None
    if include_conditions:
        # These providers are intentionally best-effort.
        weather = fetch_nws_snapshot(qth_lat, qth_lon)
        kp = fetch_kp_snapshot()
        conditions = {"weather": weather, "space_weather": kp}

    front_matter = {
        "ts_utc": ts_utc,
        "ts_local": ts_local,
        "qth": {"name": qth_name, "lat": qth_lat, "lon": qth_lon},
        "freq_khz": int(freq_khz),
        "mode": "AM",
        "conditions": conditions,
        "candidates": [
            {
                "callsign": c.station.callsign,
                "community": c.station.city,
                "state": c.station.state,
                "dist_km": round(c.dist_km, 1),
                "bearing_deg": round(c.bearing_deg, 0),
                "score": round(c.score, 3),
            }
            for c in candidates
        ],
        "match": None,
        "tags": tags or [],
    }

    body_lines = []
    if note:
        body_lines.append(note.strip())
    else:
        body_lines.append("")

    md = "---\n"
    md += yaml.safe_dump(front_matter, sort_keys=False, allow_unicode=True)
    md += "---\n"
    md += "\n".join(body_lines).rstrip() + "\n"

    path.write_text(md, encoding="utf-8")

    if editor:
        ed = os.environ.get("EDITOR", editor)
        subprocess.run([ed, str(path)], check=False)

    return path

