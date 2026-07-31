from pathlib import Path

import pytest

from article_video.database import Database
from article_video.services.article_extractor import extract_article_html
from article_video.services.fact_extractor import deterministic_facts
from article_video.services.ollama_client import OllamaClient
from article_video.services.render.motion_card_renderer import render_motion_card
from article_video.services.upload_validator import validate_upload
from article_video.services.visual_brief_generator import scene_entities
from article_video.schemas import Fact, ScriptSentence
from PIL import Image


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


def test_article_extractor_prioritizes_social_image_and_filters_icons():
    html = """
    <html><head>
      <meta property="og:title" content="Declan Rice cùng Arsenal" />
      <meta property="og:image" content="/media/rice-1200x800.jpg" />
    </head><body><article>
      <p>Đây là một đoạn nội dung đủ dài để bộ trích xuất giữ lại trong bài báo thử nghiệm.</p>
      <img src="/images/logo.svg" alt="logo" />
      <img src="/images/icon-width40height22.jpg" alt="icon" />
    </article></body></html>
    """
    article = extract_article_html(html, "https://news.example/story")
    assert article.images[0]["url"].endswith("rice-1200x800.jpg")
    assert all("logo.svg" not in item["url"] for item in article.images)
    assert all("width40height22" not in item["url"] for item in article.images)


def test_scene_entity_filter_skips_vietnamese_pronouns():
    fact = Fact(
        id="fact-entity",
        claim="Không chỉ nổi bật, Declan Rice còn dẫn dắt Arsenal.",
        source_quote="Không chỉ nổi bật, Declan Rice còn dẫn dắt Arsenal.",
        source_url="https://example.com",
        source_name="Example",
        entities=["Không", "Declan Rice", "Arsenal"],
        confidence=1,
        verification_status="verified",
    )
    sentence = ScriptSentence(
        id="sentence-entity",
        order_index=0,
        display_text=fact.claim,
        speech_text=fact.claim,
        language="vi",
        fact_ids=[fact.id],
        sentence_type="verified_fact",
    )
    assert scene_entities(sentence, {fact.id: fact})[:2] == ["Declan Rice", "Arsenal"]


def test_motion_card_has_reference_layout(tmp_path):
    media = tmp_path / "photo.jpg"
    Image.new("RGB", (1200, 800), "#466b8f").save(media)
    output = render_motion_card(
        media,
        "image",
        "TIN BÓNG ĐÁ",
        "RICE — ĐIỂM TỰA ARSENAL",
        "Declan Rice thi đấu nổi bật",
        "DECLAN RICE",
        tmp_path / "card.jpg",
    )
    with Image.open(output) as card:
        assert card.size == (1080, 1920)
        assert card.getpixel((10, 10)) != card.getpixel((540, 800))
