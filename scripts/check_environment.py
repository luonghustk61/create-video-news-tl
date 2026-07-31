import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from article_video.config import load_config
from article_video.discovery import (
    choose_ollama_models,
    discover_ollama_models,
    discover_omnivoice,
)


config = load_config()
models = discover_ollama_models(config["ollama"]["base_url"])
print("Ollama selected:", choose_ollama_models(models["names"]))
print("OmniVoice:", discover_omnivoice(config["omnivoice"]["root_path"]))
