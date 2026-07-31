from __future__ import annotations

import re

from article_video.schemas import Fact, ScriptSentence


def scene_entities(sentence: ScriptSentence, facts_by_id: dict[str, Fact]) -> list[str]:
    entities: list[str] = []
    for fact_id in sentence.fact_ids:
        fact = facts_by_id.get(fact_id)
        if fact:
            entities.extend(fact.entities)
    if not entities:
        entities = re.findall(
            r"\b[A-ZĐ][\wÀ-ỹ'-]+(?:\s+[A-ZĐ][\wÀ-ỹ'-]+){0,2}",
            sentence.display_text,
        )
    return list(dict.fromkeys(entities))


def build_search_queries(main_entity: str, text: str, year: str = "") -> list[str]:
    subject = main_entity or "football news"
    compact_context = " ".join(text.split()[:8])
    return list(
        dict.fromkeys(
            [
                f"{subject} official {year}".strip(),
                f"{subject} {compact_context}".strip(),
                f"{subject} press conference".strip(),
            ]
        )
    )
