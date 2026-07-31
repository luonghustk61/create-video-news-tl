from pathlib import Path

from article_video.config import load_config, resolve_project_path
from article_video.discovery import choose_ollama_models, discover_omnivoice


def test_default_config_keeps_storage_on_d_drive():
    config = load_config()
    assert Path(config["storage"]["root"]).drive.upper() == "D:"
    assert Path(config["storage"]["uv_cache"]).drive.upper() == "D:"
    assert resolve_project_path(config, config["app"]["projects_dir"]).drive.upper() == "D:"


def test_model_selection_uses_available_multimodal_fallback():
    selected = choose_ollama_models(["gemma4:e4b"])
    assert selected["text"] == "gemma4:e4b"
    assert selected["vision"] == "gemma4:e4b"
    assert selected["embedding"] is None


def test_omnivoice_is_discovered_inside_project():
    discovered = discover_omnivoice()
    assert discovered["found"] is True
    assert Path(str(discovered["root"])).drive.upper() == "D:"
