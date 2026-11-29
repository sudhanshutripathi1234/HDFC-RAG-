"""Load project configuration from config.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config.yaml"


def load_config(path: Path = CONFIG_PATH) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not data or "schemes" not in data:
        raise ValueError(f"Invalid config at {path}: missing schemes")
    return data


def get_schemes(config: Dict[str, Any] = None) -> List[Dict[str, str]]:
    cfg = config or load_config()
    return cfg["schemes"]


def resolve_path(relative: str) -> Path:
    path = Path(relative)
    return path if path.is_absolute() else ROOT / path
