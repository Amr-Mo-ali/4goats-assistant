"""Answer generation port, separate from orchestration and provider adapters."""

from typing import Protocol

from fourgoats_assistant.modules.answering.contracts import EvidenceContext, GenerationDraft


class AnswerGenerator(Protocol):
    def generate(self, context: EvidenceContext) -> GenerationDraft: ...
