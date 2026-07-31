from pathlib import Path

import app as video_app


def test_validated_voice_id_preserves_engine_namespace():
    assert video_app.validated_voice_id("omnivoice:29080d18") == "omnivoice:29080d18"
    assert video_app.validated_voice_id("en-GB-RyanNeural") == "en-GB-RyanNeural"
    assert video_app.validated_voice_id("omnivoice29080d18") == ""
    assert video_app.validated_voice_id("../bad-voice") == ""


def test_omnivoice_selection_is_not_sent_to_edge(monkeypatch, tmp_path: Path):
    calls = []

    def fake_omni(scenes, output_path, language, job_id, voice_preview_id=""):
        calls.append(("omni", language, voice_preview_id))
        return True

    def fake_edge(*args, **kwargs):
        calls.append(("edge",))
        return True

    monkeypatch.setattr(video_app, "create_scene_voice_audio", fake_omni)
    monkeypatch.setattr(video_app, "create_edge_scene_voice_audio", fake_edge)

    result = video_app.create_selected_scene_voice_audio(
        [{"voice_text": "Hello"}],
        tmp_path / "voice.wav",
        "en",
        "job-1",
        "omnivoice:29080d18",
        "preview-1",
    )

    assert result is True
    assert calls == [("omni", "en", "preview-1")]


def test_edge_selection_uses_edge_engine(monkeypatch, tmp_path: Path):
    calls = []

    monkeypatch.setattr(
        video_app,
        "create_scene_voice_audio",
        lambda *args, **kwargs: calls.append(("omni",)) or True,
    )
    monkeypatch.setattr(
        video_app,
        "create_edge_scene_voice_audio",
        lambda scenes, output_path, voice_id, job_id: calls.append(("edge", voice_id)) or True,
    )

    result = video_app.create_selected_scene_voice_audio(
        [{"voice_text": "Hello"}],
        tmp_path / "voice.wav",
        "en",
        "job-2",
        "en-GB-RyanNeural",
    )

    assert result is True
    assert calls == [("edge", "en-GB-RyanNeural")]
