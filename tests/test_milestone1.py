from pathlib import Path

from article_video.database import Database
from article_video.services.article_extractor import extract_article_html
from article_video.services.duration_calculator import auto_duration, word_budget
from article_video.services.fact_extractor import deterministic_facts
from article_video.services.fact_verifier import verify_facts
from article_video.services.script_auditor import audit_script
from article_video.services.script_writer import write_script
from article_video.security import UnsafeUrlError, validate_public_url


FIXTURE = Path(__file__).parent / "fixtures" / "sample_article.html"


def sample_article():
    return extract_article_html(
        FIXTURE.read_text(encoding="utf-8"),
        "https://news.example/newcastle-transfer",
    )


def test_article_extraction_ignores_navigation():
    article = sample_article()
    assert article.publisher == "Báo Thể Thao"
    assert len(article.paragraphs) >= 3
    assert "Menu quảng cáo" not in article.text
    assert article.images[0]["caption"].startswith("Nguyễn Minh")


def test_fact_schema_and_script_are_sourced():
    facts = verify_facts(deterministic_facts(sample_article()).facts)
    assert facts
    assert all(fact.source_quote and fact.source_url for fact in facts)
    script = audit_script(write_script(facts, duration=45), facts)
    assert script.render_allowed
    assert all(sentence.fact_ids for sentence in script.sentences)


def test_duration_budgets():
    assert 30 <= auto_duration(3) <= 45
    assert auto_duration(8) == 60
    assert 90 <= auto_duration(20) <= 180
    assert word_budget(60, "vi", "natural") == 150


def test_database_persists_project(tmp_path):
    database = Database(tmp_path / "test.db")
    article = sample_article()
    project_id = database.create_project(article.url)
    database.save_article(project_id, article)
    facts = verify_facts(deterministic_facts(article).facts)
    database.replace_facts(project_id, facts)
    script = audit_script(write_script(facts, duration=45), facts)
    database.save_script(project_id, script)
    bundle = database.project_bundle(project_id)
    assert bundle and bundle["article"]["title"] == article.title
    assert len(bundle["facts"]) == len(facts)
    assert bundle["script"][0]["fact_ids_json"]


def test_url_ssrf_guard():
    assert validate_public_url("https://example.com", resolve_dns=False)
    for url in ("http://127.0.0.1/test", "http://169.254.169.254/latest", "file:///tmp/a"):
        try:
            validate_public_url(url, resolve_dns=False)
        except UnsafeUrlError:
            pass
        else:
            raise AssertionError(f"unsafe URL accepted: {url}")
