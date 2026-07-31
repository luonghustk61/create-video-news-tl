from __future__ import annotations

from article_video.schemas import Fact, ScriptDocument


def repair_script(script: ScriptDocument, facts: list[Fact]) -> ScriptDocument:
    facts_by_id = {fact.id: fact for fact in facts}
    for sentence in script.sentences:
        if sentence.audit_status == "verified":
            continue
        linked = [facts_by_id.get(fact_id) for fact_id in sentence.fact_ids]
        linked = [fact for fact in linked if fact and fact.verification_status in {"verified", "qualified"}]
        if not linked:
            continue
        fact = linked[0]
        sentence.display_text = fact.claim
        sentence.speech_text = fact.claim
        sentence.sentence_type = "attributed_claim" if fact.verification_status == "qualified" else "verified_fact"
        sentence.audit_status = "pending"
        sentence.audit_notes = "Repaired from linked fact."
    return script
