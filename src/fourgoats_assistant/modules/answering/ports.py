"""Answer generation port, separate from orchestration and provider adapters."""

from typing import Protocol

from fourgoats_assistant.modules.answering.contracts import (
    EvidenceContext,
    GenerationDraft,
    PromptSnapshot,
)


class AnswerGenerator(Protocol):
    def generate(self, context: EvidenceContext) -> GenerationDraft: ...


class PromptProvider(Protocol):
    def resolve(self) -> PromptSnapshot: ...
