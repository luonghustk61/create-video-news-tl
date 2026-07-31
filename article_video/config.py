from __future__ import annotations

import os
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "default.yaml"


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config root must be a mapping: {path}")
    return data


def load_config(local_path: str | Path | None = None) -> dict[str, Any]:
    config = _read_yaml(DEFAULT_CONFIG)
    requested = local_path or os.environ.get("ARTICLE_VIDEO_CONFIG")
    local = Path(requested) if requested else PROJECT_ROOT / "config" / "local.yaml"
    if not local.is_absolute():
        local = PROJECT_ROOT / local
    config = _merge(config, _read_yaml(local))

    storage_override = os.environ.get("ARTICLE_VIDEO_STORAGE_ROOT")
    if storage_override:
        config.setdefault("storage", {})["root"] = storage_override
    return config


def resolve_project_path(config: dict[str, Any], value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    root = Path(config.get("storage", {}).get("root") or PROJECT_ROOT)
    return (root / path).resolve()
