from __future__ import annotations

import re

from article_video.schemas import Fact


def verify_facts(facts: list[Fact]) -> list[Fact]:
    for fact in facts:
        claim_tokens = set(re.findall(r"\w+", fact.claim.lower(), flags=re.UNICODE))
        quote_tokens = set(re.findall(r"\w+", fact.source_quote.lower(), flags=re.UNICODE))
        overlap = len(claim_tokens & quote_tokens) / max(1, len(claim_tokens))
        if not fact.source_quote or overlap < 0.45:
            fact.verification_status = "unverified"
            fact.confidence = min(fact.confidence, 0.45)
        elif re.search(r"\b(có thể|được cho là|theo|reportedly|could|may|might)\b", fact.source_quote, re.I):
            fact.verification_status = "qualified"
        else:
            fact.verification_status = "verified"
    return facts
