from __future__ import annotations

import uuid

from article_video.schemas import Fact, ScriptDocument, ScriptSentence

from .duration_calculator import auto_duration, estimate_duration, word_budget


def write_script(
    facts: list[Fact],
    language: str = "vi",
    duration: int | None = None,
    pace: str = "natural",
) -> ScriptDocument:
    usable = [fact for fact in facts if fact.verification_status in {"verified", "qualified"}]
    target = duration or auto_duration(len(usable))
    budget = word_budget(target, language, pace)
    sentences: list[ScriptSentence] = []
    words_used = 0
    for fact in usable:
        text = fact.claim.strip()
        count = len(text.split())
        if sentences and words_used + count > budget * 1.08:
            break
        sentence_type = "attributed_claim" if fact.verification_status == "qualified" else "verified_fact"
        sentences.append(
            ScriptSentence(
                id=uuid.uuid4().hex,
                order_index=len(sentences),
                display_text=text,
                speech_text=text,
                language=language,
                fact_ids=[fact.id],
                sentence_type=sentence_type,
            )
        )
        words_used += count
    estimated = estimate_duration(" ".join(item.speech_text for item in sentences), language, pace)
    return ScriptDocument(
        language=language,
        target_duration=target,
        estimated_duration=estimated,
        sentences=sentences,
    )
