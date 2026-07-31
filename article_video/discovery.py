from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import requests

from .config import PROJECT_ROOT


TEXT_PRIORITY = ("qwen3:14b", "qwen3:8b", "qwen2.5:14b", "qwen2.5:7b", "llama3.1:8b")
VISION_PRIORITY = ("gemma3:12b", "gemma3:4b", "qwen2.5vl", "llava")
EMBED_PRIORITY = ("embeddinggemma", "nomic-embed-text", "mxbai-embed-large")


def discover_ollama_models(base_url: str, timeout: int = 10) -> dict[str, Any]:
    response = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=timeout)
    response.raise_for_status()
    models = response.json().get("models", [])
    names = [str(item.get("name", "")) for item in models if item.get("name")]
    return {"models": models, "names": names}


def _pick(names: list[str], priority: tuple[str, ...], keywords: tuple[str, ...] = ()) -> str | None:
    normalized = {name.split(":latest")[0].lower(): name for name in names}
    for preferred in priority:
        for key, actual in normalized.items():
            if key == preferred or key.startswith(f"{preferred}:"):
                return actual
    for name in names:
        lowered = name.lower()
        if any(keyword in lowered for keyword in keywords):
            return name
    return names[0] if names else None


def choose_ollama_models(names: list[str]) -> dict[str, str | None]:
    # gemma4 is multimodal and can safely serve text/vision when preferred names are absent.
    text = _pick(names, TEXT_PRIORITY, ("qwen", "llama", "gemma"))
    vision = _pick(names, VISION_PRIORITY, ("vision", "vl", "llava", "gemma4"))
    embedding_names = [name for name in names if "embed" in name.lower()]
    embedding = _pick(embedding_names, EMBED_PRIORITY, ("embed",)) if embedding_names else None
    return {"text": text, "vision": vision, "embedding": embedding}


def discover_omnivoice(configured: str = "auto") -> dict[str, str | bool]:
    candidates: list[Path] = []
    if configured and configured != "auto":
        candidates.append(Path(configured))
    env_path = os.environ.get("OMNIVOICE_STUDIO_DIR")
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend(
        [
            PROJECT_ROOT / "OmniVoice-Studio",
            PROJECT_ROOT.parent / "OmniVoice-Studio",
            Path("D:/Business/AutoGenVid/OmniVoice-Studio"),
        ]
    )
    for root in candidates:
        resolved = root.resolve()
        python = resolved / ".venv" / "Scripts" / "python.exe"
        if resolved.exists() and python.exists():
            return {"found": True, "root": str(resolved), "python": str(python)}
    return {"found": False, "root": "", "python": ""}


def command_paths() -> dict[str, str | None]:
    return {name: shutil.which(name) for name in ("ollama", "ffmpeg", "ffprobe", "node", "npm")}
