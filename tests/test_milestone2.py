from article_video.schemas import Fact, ScriptDocument, ScriptSentence
from article_video.services.scene_planner import plan_scenes
from article_video.services.speech_normalizer_en import normalize_en
from article_video.services.speech_normalizer_vi import normalize_vi
from article_video.services.subtitles.subtitle_builder import build_subtitle_cues
from article_video.services.subtitles.text_chunker import chunk_subtitle


def test_vietnamese_speech_normalization():
    speech = normalize_vi("NUFC gửi đề nghị £45M cho tiền đạo 23 tuổi ở mùa 2026/27.")
    assert "bốn mươi lăm triệu bảng" in speech
    assert "hai mươi ba tuổi" in speech
    assert "mùa giải hai nghìn hai mươi sáu hai mươi bảy" in speech
    assert "Newcastle United" in speech


def test_english_speech_normalization():
    speech = normalize_en("NUFC made a £45m bid after a 3-1 win in 2026/27.")
    assert "forty five million pounds" in speech
    assert "three nil one" in speech
    assert "two thousand twenty six" in speech


def test_scene_planning_and_subtitles():
    fact = Fact(
        id="fact-1",
        claim="Newcastle được cho là đang theo dõi Nguyễn Minh.",
        source_quote="Newcastle được cho là đang theo dõi Nguyễn Minh.",
        source_url="https://example.com/news",
        source_name="Example",
        entities=["Newcastle", "Nguyễn Minh"],
        confidence=0.9,
        verification_status="qualified",
    )
    sentence = ScriptSentence(
        id="sentence-1",
        order_index=0,
        display_text=fact.claim,
        speech_text=fact.claim,
        language="vi",
        fact_ids=[fact.id],
        sentence_type="attributed_claim",
        audit_status="verified",
    )
    script = ScriptDocument(
        language="vi",
        target_duration=30,
        estimated_duration=5,
        render_allowed=True,
        sentences=[sentence],
    )
    scenes = plan_scenes(script, [fact])
    assert scenes and all(3 <= scene.duration <= 6.5 for scene in scenes)
    assert all(scene.fact_ids == ["fact-1"] for scene in scenes)
    assert scenes[0].main_entity == "Newcastle"
    assert any("official" in query for query in scenes[0].search_queries)
    cues = build_subtitle_cues(scenes)
    assert cues[0]["start_time"] == scenes[0].start_time
    assert cues[-1]["end_time"] == scenes[-1].end_time


def test_subtitle_chunking_avoids_orphan():
    chunks = chunk_subtitle("Newcastle đang cân nhắc một phương án chuyển nhượng rất thận trọng")
    assert all(len(chunk.split()) <= 8 for chunk in chunks)
    assert len(chunks[-1].split()) > 1
