"""Deterministic provider double: contract evidence only, never live grounding evidence."""

import json
from collections.abc import Callable

from fourgoats_assistant.modules.answering.contracts import (
    EvidenceContext,
    GenerationDraft,
    GenerationMetadata,
)


def valid_content(context: EvidenceContext) -> str:
    source = context.sources[0]
    return json.dumps(
        {
            "outcome": "answered",
            "claims": [
                {
                    "text": "Synthetic supporting claim.",
                    "references": [
                        {"source_id": source.source_id, "quote": source.passage.chunk.text}
                    ],
                }
            ],
            "clarification": "",
        }
    )


class ProviderDouble:
    def __init__(self, content: Callable[[EvidenceContext], str] = valid_content) -> None:
        self.content = content
        self.calls: list[EvidenceContext] = []

    def generate(self, context: EvidenceContext) -> GenerationDraft:
        self.calls.append(context)
        metadata = GenerationMetadata("test-double", "test-double", None, None, 1, 1, 2, 0.0)
        return GenerationDraft(self.content(context), metadata)
