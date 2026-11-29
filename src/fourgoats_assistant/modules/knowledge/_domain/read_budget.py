"""Request-local accounting shared by bounded guarded reads, including final rechecks."""

from dataclasses import dataclass, field


class ChunkReadBudgetExceeded(Exception):
    def __init__(self) -> None:
        super().__init__("guarded chunk-read budget exceeded")


@dataclass(slots=True)
class ChunkReadBudget:
    """Internal mutable allowance; retrieval limits themselves remain immutable.

    Reserve before fetching binary fields or reconstructing chunks. Rejected and
    repeated reads consume allowance too; an exhausted search never returns partial output.
    """

    max_source_bytes: int
    max_chunks: int
    max_text_bytes: int
    max_record_bytes: int
    max_window_characters: int = 4_000_000
    source_bytes: int = field(default=0, init=False)
    chunks: int = field(default=0, init=False)
    text_bytes: int = field(default=0, init=False)
    record_bytes: int = field(default=0, init=False)
    window_characters: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        for value in (
            self.max_source_bytes,
            self.max_chunks,
            self.max_text_bytes,
            self.max_record_bytes,
            self.max_window_characters,
        ):
            if type(value) is not int or value <= 0:
                raise ValueError("chunk-read limits must be positive integers")

    def reserve(
        self,
        *,
        source_bytes: int = 0,
        chunks: int = 0,
        text_bytes: int = 0,
        record_bytes: int = 0,
        window_characters: int = 0,
    ) -> None:
        if (
            self.source_bytes + source_bytes > self.max_source_bytes
            or self.chunks + chunks > self.max_chunks
            or self.text_bytes + text_bytes > self.max_text_bytes
            or self.record_bytes + record_bytes > self.max_record_bytes
            or self.window_characters + window_characters > self.max_window_characters
        ):
            raise ChunkReadBudgetExceeded()
        self.source_bytes += source_bytes
        self.chunks += chunks
        self.text_bytes += text_bytes
        self.record_bytes += record_bytes
        self.window_characters += window_characters
