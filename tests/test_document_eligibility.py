from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from fourgoats_assistant.document_eligibility import (
    EligibilityReason,
    RequestContext,
    evaluate_eligibility,
)
from fourgoats_assistant.document_metadata import DocumentMetadata, Platform

NOW = datetime(2026, 6, 1, tzinfo=UTC)
EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "documents"


@pytest.mark.parametrize(
    ("updates", "reason"),
    [
        ({"visibility": "internal"}, EligibilityReason.NOT_PUBLIC),
        ({"status": "draft"}, EligibilityReason.NOT_APPROVED),
        ({"status": "archived"}, EligibilityReason.NOT_APPROVED),
        ({"effective_from": NOW + timedelta(microseconds=1)}, EligibilityReason.NOT_YET_EFFECTIVE),
        ({"effective_until": NOW - timedelta(microseconds=1)}, EligibilityReason.EXPIRED),
        ({"effective_until": NOW}, EligibilityReason.EXPIRED),
        ({"effective_from": NOW}, EligibilityReason.ELIGIBLE),
        ({"effective_until": NOW + timedelta(microseconds=1)}, EligibilityReason.ELIGIBLE),
    ],
)
def test_valid_metadata_can_be_ineligible_at_precise_boundaries(
    metadata_payload: dict[str, object], updates: dict[str, object], reason: EligibilityReason
) -> None:
    metadata = DocumentMetadata.model_validate(metadata_payload | updates)
    decision = evaluate_eligibility(metadata, RequestContext(platform=Platform.ANDROID), now=NOW)
    assert decision.reason is reason
    assert decision.eligible is (reason is EligibilityReason.ELIGIBLE)


@pytest.mark.parametrize("platform", list(Platform))
@pytest.mark.parametrize("version", [None, "unknown-release"])
def test_version_independent_content_needs_no_request_version(
    metadata: DocumentMetadata, platform: Platform, version: str | None
) -> None:
    assert evaluate_eligibility(
        metadata, RequestContext(platform=platform, version=version), now=NOW
    ).eligible


@pytest.mark.parametrize("version", [None, "demo-1.0"])
def test_unknown_platform_is_denied_even_for_version_independent_content(
    metadata: DocumentMetadata, version: str | None
) -> None:
    assert (
        evaluate_eligibility(metadata, RequestContext(version=version), now=NOW).reason
        is EligibilityReason.PLATFORM_UNKNOWN
    )


def test_independent_content_still_obeys_platform_scope(
    metadata_payload: dict[str, object],
) -> None:
    metadata_payload["applicability"] = {"kind": "version_independent", "platforms": ["website"]}
    decision = evaluate_eligibility(
        DocumentMetadata.model_validate(metadata_payload),
        RequestContext(platform=Platform.ANDROID),
        now=NOW,
    )
    assert decision.reason is EligibilityReason.PLATFORM_MISMATCH


@pytest.mark.parametrize(
    ("platform", "version", "reason"),
    [
        (Platform.ANDROID, "1.0", EligibilityReason.ELIGIBLE),
        (Platform.ANDROID, "1.1", EligibilityReason.ELIGIBLE),
        (Platform.IOS, "2.0", EligibilityReason.ELIGIBLE),
        (Platform.ANDROID, "2.0", EligibilityReason.VERSION_MISMATCH),
        (Platform.IOS, "1.0", EligibilityReason.VERSION_MISMATCH),
        (Platform.WEBSITE, "1.0", EligibilityReason.PLATFORM_MISMATCH),
        (Platform.WEBSITE, None, EligibilityReason.PLATFORM_MISMATCH),
        (Platform.IOS, "2", EligibilityReason.VERSION_MISMATCH),
        (Platform.IOS, "02.0", EligibilityReason.VERSION_MISMATCH),
        (Platform.IOS, "3.0", EligibilityReason.VERSION_MISMATCH),
        (Platform.IOS, None, EligibilityReason.VERSION_UNKNOWN),
        (None, "1.0", EligibilityReason.PLATFORM_UNKNOWN),
    ],
)
def test_multiple_releases_never_leak_versions_across_platforms(
    metadata_payload: dict[str, object],
    platform: Platform | None,
    version: str | None,
    reason: EligibilityReason,
) -> None:
    metadata_payload["applicability"] = {
        "kind": "specific_releases",
        "releases": [
            {"platform": "android", "version": "1.0"},
            {"platform": "android", "version": "1.1"},
            {"platform": "ios", "version": "2.0"},
        ],
    }
    decision = evaluate_eligibility(
        DocumentMetadata.model_validate(metadata_payload),
        RequestContext(platform=platform, version=version),
        now=NOW,
    )
    assert decision.reason is reason


def test_identical_version_on_distinct_platforms_is_not_a_duplicate(
    metadata_payload: dict[str, object],
) -> None:
    metadata_payload["applicability"] = {
        "kind": "specific_releases",
        "releases": [
            {"platform": "android", "version": "1.0"},
            {"platform": "ios", "version": "1.0"},
        ],
    }
    metadata = DocumentMetadata.model_validate(metadata_payload)
    for platform in (Platform.ANDROID, Platform.IOS):
        assert evaluate_eligibility(
            metadata, RequestContext(platform=platform, version="1.0"), now=NOW
        ).eligible


def test_equivalent_aware_times_have_identical_boundary_decisions(
    metadata_payload: dict[str, object],
) -> None:
    metadata_payload["effective_from"] = "2026-06-01T02:00:00+02:00"
    metadata_payload["effective_until"] = "2026-06-02T03:00:00+03:00"
    metadata = DocumentMetadata.model_validate(metadata_payload)
    context = RequestContext(platform=Platform.IOS)
    offset = timezone(timedelta(hours=-5))
    for instant, reason in [
        (NOW - timedelta(microseconds=1), EligibilityReason.NOT_YET_EFFECTIVE),
        (NOW, EligibilityReason.ELIGIBLE),
        (NOW + timedelta(days=1), EligibilityReason.EXPIRED),
    ]:
        assert evaluate_eligibility(metadata, context, now=instant).reason is reason
        assert (
            evaluate_eligibility(metadata, context, now=instant.astimezone(offset)).reason is reason
        )


def test_decisions_use_only_supplied_time_and_do_not_mutate_metadata(
    metadata: DocumentMetadata,
) -> None:
    original = metadata.model_dump_json()
    context = RequestContext(platform=Platform.WEBSITE)
    earlier = metadata.effective_from - timedelta(days=1)
    first = evaluate_eligibility(metadata, context, now=earlier)
    assert evaluate_eligibility(metadata, context, now=NOW).eligible
    assert evaluate_eligibility(metadata, context, now=earlier) == first
    assert first.reason is EligibilityReason.NOT_YET_EFFECTIVE
    assert metadata.model_dump_json() == original


def test_naive_policy_clock_is_a_caller_error(metadata: DocumentMetadata) -> None:
    with pytest.raises(ValueError, match="now must be timezone-aware"):
        evaluate_eligibility(metadata, RequestContext(), now=datetime(2026, 6, 1))


def test_first_failure_order_is_stable(metadata_payload: dict[str, object]) -> None:
    metadata_payload.update(
        visibility="internal", status="draft", effective_from="2027-01-01T00:00:00Z"
    )
    assert (
        evaluate_eligibility(
            DocumentMetadata.model_validate(metadata_payload), RequestContext(), now=NOW
        ).reason
        is EligibilityReason.NOT_PUBLIC
    )


@pytest.mark.parametrize(
    "payload", [{"platform": "desktop"}, {"version": 1.0}, {"version": " "}, {"extra": True}]
)
def test_invalid_request_context_is_not_an_eligibility_decision(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RequestContext.model_validate(payload)


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("product", EligibilityReason.ELIGIBLE),
        ("mobile-release", EligibilityReason.ELIGIBLE),
        ("internal-support", EligibilityReason.NOT_PUBLIC),
    ],
)
def test_synthetic_examples_have_expected_public_decisions(
    name: str, reason: EligibilityReason
) -> None:
    metadata = DocumentMetadata.model_validate_json(
        (EXAMPLES / f"{name}.metadata.json").read_text(encoding="utf-8")
    )
    assert (
        evaluate_eligibility(
            metadata, RequestContext(platform=Platform.ANDROID, version="demo-1.0"), now=NOW
        ).reason
        is reason
    )
