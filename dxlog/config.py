from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import yaml


@dataclass(frozen=True)
class QTH:
    name: str
    lat: float
    lon: float


@dataclass(frozen=True)
class PathsCfg:
    log_dir: Path
    cache_dir: Path


@dataclass(frozen=True)
class AppConfig:
    qth: QTH
    paths: PathsCfg
    editor: str


def _default_config_path() -> Path:
    return Path.home() / ".config" / "swl" / "config.yaml"


def load_config(path: Optional[Path] = None) -> AppConfig:
    """
    Loads ~/.config/swl/config.yaml (creates a starter file if missing).
    """
    cfg_path = path or _default_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)

    if not cfg_path.exists():
        starter = {
            "qth": {"name": "Geocenter of USA", "lat": 44.97, "lon": -103.8},
            "paths": {
                "log_dir": str(Path.home() / "swl-logs"),
                "cache_dir": str(Path.home() / ".local" / "share" / "swl"),
            },
            "editor": "nvim",
        }
        cfg_path.write_text(yaml.safe_dump(starter, sort_keys=False), encoding="utf-8")

    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    qth = data.get("qth", {})
    paths = data.get("paths", {})

    return AppConfig(
        qth=QTH(
            name=str(qth.get("name", "Geocenter of USA")),
            lat=float(qth.get("lat", 44.97)),
            lon=float(qth.get("lon", -103.8)),
        ),
        paths=PathsCfg(
            log_dir=Path(
                paths.get("log_dir", str(Path.home() / "swl-logs"))
            ).expanduser(),
            cache_dir=Path(
                paths.get(
                    "cache_dir", str(Path.home() / ".local" / "share" / "swl")
                )
            ).expanduser(),
        ),
        editor=str(data.get("editor", "nvim")),
    )

