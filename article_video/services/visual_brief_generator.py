from __future__ import annotations

import re
import unicodedata

from article_video.schemas import Fact, ScriptSentence


_NON_ENTITIES = {
    "anh", "bên", "cả", "các", "còn", "cũng", "cuộc", "cơn", "đây", "điểm",
    "điều", "đỉnh", "đó", "dù", "hlv", "khác", "khi", "không", "một", "nhưng",
    "pháo", "quả", "sau", "theo", "trận", "trong", "trước", "và", "với",
    "he", "however", "it", "later", "meanwhile", "she", "that", "the", "this",
}
_CONTEXT_ENTITIES = {
    "champions league", "premier league", "world cup", "quả bóng vàng",
    "cúp c1", "football", "soccer",
}


def _fold(value: str) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFKD", value.lower())
        if not unicodedata.combining(char)
    ).replace("đ", "d")


_FOLDED_NON_ENTITIES = {_fold(item) for item in _NON_ENTITIES}
_FOLDED_CONTEXT_ENTITIES = {_fold(item) for item in _CONTEXT_ENTITIES}


def _meaningful_entity(value: str) -> bool:
    folded = _fold(value.strip(" “”-:,.!?"))
    return len(folded) >= 3 and folded not in _FOLDED_NON_ENTITIES


def meaningful_entities(values: list[str]) -> list[str]:
    filtered = list(dict.fromkeys(item.strip() for item in values if _meaningful_entity(item)))
    specific = [item for item in filtered if _fold(item) not in _FOLDED_CONTEXT_ENTITIES]
    context = [item for item in filtered if item not in specific]
    return specific + context


def scene_entities(sentence: ScriptSentence, facts_by_id: dict[str, Fact]) -> list[str]:
    entities: list[str] = []
    for fact_id in sentence.fact_ids:
        fact = facts_by_id.get(fact_id)
        if fact:
            entities.extend(fact.entities)
    entities.extend(
        re.findall(
            r"\b[A-ZĐ][\wÀ-ỹ'-]+(?:\s+[A-ZĐ][\wÀ-ỹ'-]+){0,2}",
            sentence.display_text,
        )
    )
    return meaningful_entities(entities)


def build_search_queries(main_entity: str, text: str, year: str = "") -> list[str]:
    subject = main_entity or "football news"
    compact_context = " ".join(text.split()[:12])
    return list(
        dict.fromkeys(
            [
                f"{subject} {compact_context}".strip(),
                f"{subject} football match photo {year}".strip(),
                f"{subject} official {year}".strip(),
                f"{subject} press conference".strip(),
            ]
        )
    )
