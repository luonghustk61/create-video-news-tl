from __future__ import annotations

import re

from article_video.schemas import Fact, ScriptDocument


def audit_script(script: ScriptDocument, facts: list[Fact]) -> ScriptDocument:
    facts_by_id = {fact.id: fact for fact in facts}
    render_allowed = True
    for sentence in script.sentences:
        if sentence.sentence_type in {"editorial_intro", "transition", "conclusion"}:
            sentence.audit_status = "verified"
            continue
        linked = [facts_by_id.get(fact_id) for fact_id in sentence.fact_ids]
        linked = [fact for fact in linked if fact]
        if not linked:
            sentence.audit_status = "unsupported"
            sentence.audit_notes = "Fact sentence has no valid fact_ids."
            render_allowed = False
            continue
        source = " ".join(fact.claim for fact in linked)
        source_numbers = set(re.findall(r"\d+(?:[.,]\d+)?", source))
        sentence_numbers = set(re.findall(r"\d+(?:[.,]\d+)?", sentence.display_text))
        if not sentence_numbers.issubset(source_numbers):
            sentence.audit_status = "wrong_number"
            sentence.audit_notes = "Sentence contains a number absent from linked facts."
            render_allowed = False
        elif any(fact.verification_status not in {"verified", "qualified"} for fact in linked):
            sentence.audit_status = "unsupported"
            sentence.audit_notes = "Linked fact is not verified or qualified."
            render_allowed = False
        elif any(fact.verification_status == "qualified" for fact in linked) and sentence.sentence_type != "attributed_claim":
            sentence.audit_status = "misleading_certainty"
            sentence.audit_notes = "Qualified source must stay attributed."
            render_allowed = False
        else:
            sentence.audit_status = "verified"
            sentence.audit_notes = ""
    script.audit_rounds += 1
    script.render_allowed = render_allowed and bool(script.sentences)
    return script
