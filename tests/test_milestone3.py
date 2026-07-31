from PIL import Image

from article_video.database import Database
from article_video.models import ArticleDocument
from article_video.schemas import Fact, MediaCandidate, ScenePlan
from article_video.services.graphics.card_renderer import render_fact_card
from article_video.services.media.media_pipeline import MediaPipeline
from article_video.services.media.media_ranker import score_candidate


def scene_and_fact():
    fact = Fact(
        id="fact-1",
        claim="Newcastle được cho là đang theo dõi Nguyễn Minh.",
        source_quote="Newcastle được cho là đang theo dõi Nguyễn Minh.",
        source_url="https://example.com/article",
        source_name="Example News",
        entities=["Newcastle", "Nguyễn Minh"],
        confidence=0.9,
        verification_status="qualified",
    )
    scene = ScenePlan(
        id="scene-1",
        order_index=0,
        duration=5,
        voice_text=fact.claim,
        speech_text=fact.claim,
        subtitle_text=fact.claim,
        overlay_label="THEO NGUỒN",
        overlay_headline="NEWCASTLE THEO DÕI NGUYỄN MINH",
        fact_ids=[fact.id],
        visual_brief="Nguyễn Minh và Newcastle, bối cảnh bóng đá",
        main_entity="Nguyễn Minh",
        secondary_entities=["Newcastle"],
        search_queries=["Nguyễn Minh Newcastle official"],
    )
    return scene, fact


def test_media_scoring_rejects_unrelated_content():
    scene, _ = scene_and_fact()
    relevant = MediaCandidate(
        id="1",
        scene_id=scene.id,
        title="Nguyễn Minh at Newcastle training",
        caption="Nguyễn Minh football",
        source_domain="commons.wikimedia.org",
        license_name="CC BY-SA",
        width=1600,
        height=1000,
    )
    unrelated = MediaCandidate(
        id="2",
        scene_id=scene.id,
        title="Rice field",
        caption="A green landscape",
        source_domain="example.com",
        license_name="unknown",
    )
    assert score_candidate(relevant, scene).final_score > score_candidate(unrelated, scene).final_score
    assert "Main entity is absent" in unrelated.validation_notes


def test_graphic_fallback_is_vertical_and_fact_backed(tmp_path):
    scene, fact = scene_and_fact()
    output = render_fact_card(scene, [fact], tmp_path / "card.png")
    with Image.open(output) as image:
        assert image.size == (1080, 1920)


def test_media_pipeline_uses_graphic_when_no_safe_image(tmp_path):
    scene, fact = scene_and_fact()

    class EmptyArticle:
        images = []
        canonical_url = "https://example.com/article"
        title = "Example"

    candidates, selected = MediaPipeline().select_or_graphic(
        scene, EmptyArticle(), [fact], tmp_path, include_external=False
    )
    assert selected.media_type == "graphic"
    assert selected.approved
    assert selected.final_score == 100
    assert candidates[-1].local_path


def test_media_selection_persists(tmp_path):
    scene, fact = scene_and_fact()
    database = Database(tmp_path / "media.db")
    project_id = database.create_project("https://example.com/article")
    article = ArticleDocument(
        url="https://example.com/article",
        canonical_url="https://example.com/article",
        publisher="Example",
        title="Football",
        paragraphs=[fact.claim],
    )
    database.save_article(project_id, article)
    database.replace_facts(project_id, [fact])
    database.replace_scenes(project_id, [scene])
    _, selected = MediaPipeline().select_or_graphic(
        scene, article, [fact], tmp_path / "graphics", include_external=False
    )
    database.replace_media_candidates(scene.id, [selected], selected)
    bundle = database.project_bundle(project_id)
    assert bundle["media"][0]["selected"] == 1
    assert database.media_candidate(selected.id)["local_path"].endswith(".png")
