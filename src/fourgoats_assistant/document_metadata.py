"""Versioned document metadata; validation performs no I/O or authorization."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)


def _require_nonblank_text(value: str) -> str:
    if not value or value != value.strip():
        raise ValueError("text must be nonblank and have no surrounding whitespace")
    return value


NonblankText = Annotated[
    str, StringConstraints(strict=True, min_length=1), AfterValidator(_require_nonblank_text)
]


def _parse_timestamp(value: object) -> datetime:
    # Accept explicit ISO 8601 text or datetime, never numeric epoch coercion.
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("timestamp must be a datetime or ISO 8601 string with a timezone")


def _as_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


Timestamp = Annotated[AwareDatetime, BeforeValidator(_parse_timestamp), AfterValidator(_as_utc)]


class Platform(StrEnum):
    ANDROID = "android"
    IOS = "ios"
    WEBSITE = "website"


class Visibility(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"


class LifecycleStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    ARCHIVED = "archived"


class _MetadataModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class ApplicationRelease(_MetadataModel):
    platform: Platform
    version: NonblankText


class VersionIndependent(_MetadataModel):
    kind: Literal["version_independent"]
    platforms: Annotated[tuple[Platform, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def reject_duplicate_platforms(self) -> Self:
        if len(self.platforms) != len(set(self.platforms)):
            raise ValueError("duplicate applicable platforms")
        return self


class SpecificReleases(_MetadataModel):
    kind: Literal["specific_releases"]
    releases: Annotated[tuple[ApplicationRelease, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def reject_duplicate_releases(self) -> Self:
        if len(self.releases) != len(set(self.releases)):
            raise ValueError("duplicate platform/release pairs")
        return self


class DocumentMetadata(_MetadataModel):
    """Approval is declared metadata; a trusted publisher must establish its authority."""

    schema_version: Literal["1"]
    document_id: NonblankText
    revision: NonblankText
    title: NonblankText
    department: NonblankText
    owner: NonblankText
    # A small language-tag subset, e.g. ar, en, ar-EG, zh-Hant; no normalization.
    language: Annotated[
        str, StringConstraints(strict=True, pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
    ]
    visibility: Visibility
    status: LifecycleStatus
    applicability: Annotated[VersionIndependent | SpecificReleases, Field(discriminator="kind")]
    effective_from: Timestamp
    effective_until: Timestamp | None = None
    source_ref: NonblankText

    @model_validator(mode="after")
    def require_positive_validity_interval(self) -> Self:
        if self.effective_until is not None and self.effective_until <= self.effective_from:
            raise ValueError("effective_until must be later than effective_from")
        return self
