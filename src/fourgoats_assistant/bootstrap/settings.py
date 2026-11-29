"""Small validated configuration contract; no external services at this milestone."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Self


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    PRODUCTION = "production"


@dataclass(frozen=True, slots=True)
class Settings:
    environment: Environment

    @classmethod
    def from_env(cls, values: Mapping[str, str] | None = None) -> Self:
        """An unset environment defaults to local; empty or invalid values fail startup."""
        source = os.environ if values is None else values
        value = source.get("FOURGOATS_ENVIRONMENT", "local")
        try:
            environment = Environment(value)
        except ValueError:
            # Do not echo arbitrary environment values into startup logs.
            raise ValueError("FOURGOATS_ENVIRONMENT must be local, test, or production") from None
        return cls(environment=environment)
