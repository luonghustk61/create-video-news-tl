from pathlib import Path

import pytest

from article_video.database import Database
from article_video.services.article_extractor import extract_article_html
from article_video.services.fact_extractor import deterministic_facts
from article_video.services.ollama_client import OllamaClient
from article_video.services.upload_validator import validate_upload


FIXTURE = Path(__file__).parent / "fixtures" / "sample_article.html"


def test_same_article_can_be_saved_in_multiple_projects(tmp_path):
    article = extract_article_html(
        FIXTURE.read_text(encoding="utf-8"),
        "https://news.example/newcastle-transfer",
    )
    facts = deterministic_facts(article).facts
    database = Database(tmp_path / "repeat.db")
    first = database.create_project(article.url)
    second = database.create_project(article.url)
    for project_id in (first, second):
        database.save_article(project_id, article)
        database.replace_facts(project_id, facts)
    assert len(database.project_bundle(first)["facts"]) == len(facts)
    assert len(database.project_bundle(second)["facts"]) == len(facts)


def test_upload_validator_rejects_fake_image(tmp_path):
    fake = tmp_path / "not-really-an-image.jpg"
    fake.write_text("not image bytes", encoding="utf-8")
    with pytest.raises(ValueError, match="ảnh hợp lệ"):
        validate_upload(fake)


def test_ollama_health_has_stable_shape():
    health = OllamaClient("http://127.0.0.1:11434", "gemma4:e4b", timeout=3).health()
    assert "ok" in health
    assert health["selected"] == "gemma4:e4b"
