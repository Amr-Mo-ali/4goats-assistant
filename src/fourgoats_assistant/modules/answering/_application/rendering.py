"""Render only application-derived citation markers; never render provider reasoning."""

import re

from fourgoats_assistant.modules.answering.contracts import AnswerOutcome, GroundedAnswer


def plain(text: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()<>#!|])", r"\\\1", text)


def render_answer(answer: GroundedAnswer) -> str:
    egyptian = answer.evidence.request.language == "ar-EG"
    if answer.response.outcome is AnswerOutcome.INSUFFICIENT:
        return (
            "المعلومات المتاحة مش كفاية عشان أجاوب السؤال ده."
            if egyptian
            else "The available evidence does not support an answer."
        )
    if answer.response.outcome is AnswerOutcome.CLARIFICATION:
        return plain(answer.response.clarification)
    sources = {source.source_id: source for source in answer.evidence.sources}
    used: dict[str, int] = {}
    lines = []
    for claim in answer.response.claims:
        ids = tuple(dict.fromkeys(reference.source_id for reference in claim.references))
        for source_id in ids:
            if source_id not in used:
                used[source_id] = len(used) + 1
        lines.append(
            plain(claim.text) + " " + " ".join(f"[{used[source_id]}]" for source_id in ids)
        )
    lines.append("")
    for source_id, number in used.items():
        passage = sources[source_id].passage
        chunk = passage.chunk
        lines.append(
            f"[{number}] {plain(chunk.document_id)}/{plain(chunk.revision)} "
            f"[{chunk.start_byte},{chunk.end_byte}) chunk={chunk.chunk_id}"
        )
    return "\n".join(lines)
