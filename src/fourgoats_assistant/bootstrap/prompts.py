"""Project prompt settings and explicit composition; no SDK import on bundled paths."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from fourgoats_assistant.modules.answering.api import BundledPromptProvider
from fourgoats_assistant.modules.answering.contracts import PromptUnavailable
from fourgoats_assistant.modules.answering.ports import PromptProvider
from fourgoats_assistant.observability.contracts import Telemetry


@dataclass(frozen=True, slots=True)
class PromptConfig:
    source: str = "bundled"
    name: str = "4goats/grounded-answer"
    label: str | None = None
    version: int | None = None

    def __post_init__(self) -> None:
        if (
            self.source not in ("bundled", "langfuse")
            or re.fullmatch(r"[A-Za-z0-9_./-]{1,120}", self.name) is None
            or (
                self.label is not None and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", self.label) is None
            )
            or (self.version is not None and (type(self.version) is not int or self.version < 1))
            or (self.label is not None and self.version is not None)
            or (self.source == "langfuse" and self.label is None and self.version is None)
            or self.label == "latest"
        ):
            raise PromptUnavailable()

    @classmethod
    def from_mapping(cls, values: Mapping[str, str]) -> "PromptConfig":
        raw = values.get("FOURGOATS_PROMPT_VERSION", "")
        if raw and (not raw.isascii() or not raw.isdecimal() or len(raw) > 9):
            raise PromptUnavailable()
        return cls(
            values.get("FOURGOATS_PROMPT_SOURCE", "bundled"),
            values.get("FOURGOATS_PROMPT_NAME", "4goats/grounded-answer"),
            values.get("FOURGOATS_PROMPT_LABEL") or None,
            int(raw) if raw else None,
        )


def compose_prompts(config: PromptConfig, telemetry: Telemetry) -> PromptProvider:
    if config.source == "bundled":
        return BundledPromptProvider()
    if telemetry.backend is None or telemetry.status != "ready":
        raise PromptUnavailable()
    from fourgoats_assistant.modules.answering._adapters.langfuse_prompts import (
        LangfusePromptProvider,
    )

    return LangfusePromptProvider(
        telemetry.backend.client, name=config.name, label=config.label, version=config.version
    )
