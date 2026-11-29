"""Read-only observation views; existing business values satisfy these structurally."""

from collections.abc import Sequence
from typing import Protocol


class GenerationMetadataView(Protocol):
    @property
    def configured_model(self) -> str: ...
    @property
    def returned_model(self) -> str | None: ...
    @property
    def request_id(self) -> str | None: ...
    @property
    def system_fingerprint(self) -> str | None: ...
    @property
    def latency_seconds(self) -> float: ...
    @property
    def prompt_version(self) -> str: ...
    @property
    def schema_version(self) -> str: ...
    @property
    def prompt_tokens(self) -> int | None: ...
    @property
    def completion_tokens(self) -> int | None: ...
    @property
    def total_tokens(self) -> int | None: ...


class OutcomeView(Protocol):
    @property
    def value(self) -> str: ...


class ReferenceView(Protocol):
    @property
    def quote(self) -> str: ...


class ClaimView(Protocol):
    @property
    def text(self) -> str: ...
    @property
    def references(self) -> Sequence[ReferenceView]: ...


class ResponseView(Protocol):
    @property
    def outcome(self) -> OutcomeView: ...
    @property
    def claims(self) -> Sequence[ClaimView]: ...
    @property
    def clarification(self) -> str: ...


class ChunkView(Protocol):
    @property
    def text(self) -> str: ...


class PassageView(Protocol):
    @property
    def chunk(self) -> ChunkView: ...


class SourceView(Protocol):
    @property
    def passage(self) -> PassageView: ...


class EvidenceView(Protocol):
    @property
    def sources(self) -> Sequence[SourceView]: ...


class DeliveredAnswerView(Protocol):
    @property
    def response(self) -> ResponseView: ...
    @property
    def evidence(self) -> EvidenceView: ...
