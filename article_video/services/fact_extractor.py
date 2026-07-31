from __future__ import annotations

import hashlib
import re

from article_video.models import ArticleDocument
from article_video.schemas import Fact, FactCollection

from .ollama_client import OllamaClient


SYSTEM_PROMPT = """
Trích xuất claim nguyên tử từ bài báo bóng đá. Giữ nguyên số, ngày, tên riêng và
mức độ chắc chắn. Với từ như "reportedly", "được cho là", "có thể", claim phải
giữ cách quy thuộc nguồn. source_quote phải là đoạn nguyên văn hỗ trợ claim.
Không thêm kiến thức ngoài bài.
"""


def _fact_id(index: int, claim: str) -> str:
    return f"fact-{index + 1:03d}-{hashlib.sha1(claim.encode('utf-8')).hexdigest()[:8]}"


def deterministic_facts(article: ArticleDocument, limit: int = 18) -> FactCollection:
    facts: list[Fact] = []
    for paragraph_index, paragraph in enumerate(article.paragraphs):
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        for sentence in sentences:
            sentence = " ".join(sentence.split())
            if len(sentence) < 35:
                continue
            qualified = bool(re.search(r"\b(có thể|được cho là|theo|reportedly|could|may|might)\b", sentence, re.I))
            fact = Fact(
                id=_fact_id(len(facts), sentence),
                claim=sentence,
                source_quote=sentence,
                source_url=article.canonical_url,
                source_name=article.publisher,
                paragraph_index=paragraph_index,
                entities=re.findall(r"\b[A-ZĐ][\wÀ-ỹ'-]+(?:\s+[A-ZĐ][\wÀ-ỹ'-]+){0,2}", sentence),
                confidence=0.78 if qualified else 0.86,
                verification_status="qualified" if qualified else "verified",
            )
            facts.append(fact)
            if len(facts) >= limit:
                return FactCollection(facts=facts)
    return FactCollection(facts=facts, warnings=[] if facts else ["No atomic facts were extracted."])


def extract_facts(article: ArticleDocument, client: OllamaClient | None = None) -> FactCollection:
    if client:
        try:
            result = client.structured(
                SYSTEM_PROMPT,
                f"URL: {article.canonical_url}\nPublisher: {article.publisher}\n\n{article.text[:24000]}",
                FactCollection,
            )
            normalized = []
            for index, fact in enumerate(result.facts):
                fact.id = fact.id or _fact_id(index, fact.claim)
                fact.source_url = fact.source_url or article.canonical_url
                fact.source_name = fact.source_name or article.publisher
                normalized.append(fact)
            if normalized:
                result.facts = normalized
                return result
        except Exception as exc:
            fallback = deterministic_facts(article)
            fallback.warnings.append(f"Ollama fact extraction fallback: {type(exc).__name__}")
            return fallback
    return deterministic_facts(article)
