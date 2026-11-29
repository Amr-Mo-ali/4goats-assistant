"""Pure public-assistant eligibility policy, separate from metadata validation."""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    DocumentMetadata,
    LifecycleStatus,
    NonblankText,
    Platform,
    VersionIndependent,
    Visibility,
)


class RequestContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    platform: Platform | None = None
    version: NonblankText | None = None


class EligibilityReason(StrEnum):
    ELIGIBLE = "eligible"
    NOT_PUBLIC = "not_public"
    NOT_APPROVED = "not_approved"
    NOT_YET_EFFECTIVE = "not_yet_effective"
    EXPIRED = "expired"
    PLATFORM_UNKNOWN = "platform_unknown"
    PLATFORM_MISMATCH = "platform_mismatch"
    VERSION_UNKNOWN = "version_unknown"
    VERSION_MISMATCH = "version_mismatch"


@dataclass(frozen=True, slots=True)
class EligibilityDecision:
    reason: EligibilityReason

    @property
    def eligible(self) -> bool:
        return self.reason is EligibilityReason.ELIGIBLE


def evaluate_eligibility(
    metadata: DocumentMetadata, context: RequestContext, *, now: datetime
) -> EligibilityDecision:
    """Return the first failed constraint in stable policy order; never read the clock.

    Inputs must already be validated. Unknown platform always denies use, including
    version-independent documents. Versions are exact, platform-scoped identifiers.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    instant = now.astimezone(UTC)

    if metadata.visibility is not Visibility.PUBLIC:
        return EligibilityDecision(EligibilityReason.NOT_PUBLIC)
    if metadata.status is not LifecycleStatus.APPROVED:
        return EligibilityDecision(EligibilityReason.NOT_APPROVED)
    if instant < metadata.effective_from:
        return EligibilityDecision(EligibilityReason.NOT_YET_EFFECTIVE)
    if metadata.effective_until is not None and instant >= metadata.effective_until:
        return EligibilityDecision(EligibilityReason.EXPIRED)
    if context.platform is None:
        return EligibilityDecision(EligibilityReason.PLATFORM_UNKNOWN)

    applicability = metadata.applicability
    if isinstance(applicability, VersionIndependent):
        if context.platform not in applicability.platforms:
            return EligibilityDecision(EligibilityReason.PLATFORM_MISMATCH)
    else:
        releases = tuple(r for r in applicability.releases if r.platform is context.platform)
        if not releases:
            return EligibilityDecision(EligibilityReason.PLATFORM_MISMATCH)
        if context.version is None:
            return EligibilityDecision(EligibilityReason.VERSION_UNKNOWN)
        if not any(r.version == context.version for r in releases):
            return EligibilityDecision(EligibilityReason.VERSION_MISMATCH)

    return EligibilityDecision(EligibilityReason.ELIGIBLE)
