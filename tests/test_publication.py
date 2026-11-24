from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier
from typing import cast

import pytest
from pydantic import ValidationError

from fourgoats_assistant.document_artifact import DocumentArtifact, build_document_artifact
from fourgoats_assistant.document_eligibility import (
    EligibilityReason,
    RequestContext,
    evaluate_eligibility,
)
from fourgoats_assistant.document_metadata import DocumentMetadata, Platform
from fourgoats_assistant.publication import (
    ArtifactNotAdmissible,
    InvalidPublicationConfiguration,
    InvalidPublicationRecord,
    InvalidPublicationTime,
    PublicationAuthorization,
    PublicationCatalog,
    PublicationDenied,
    PublicationError,
    PublicationRecord,
    PublicationService,
    PublicationState,
    RevisionConflict,
    RevisionIdentity,
    RevisionNotFound,
)
from fourgoats_assistant.publication_catalog import InMemoryPublicationCatalog

NOW = datetime(2026, 6, 1, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)
EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "documents"
AUTHORIZATION = PublicationAuthorization(
    publishers=frozenset({"publisher", "second-publisher"}),
    withdrawers=frozenset({"withdrawer", "second-withdrawer"}),
)


@pytest.fixture
def catalog(publication_catalog: PublicationCatalog) -> PublicationCatalog:
    return publication_catalog


@pytest.fixture
def service(catalog: PublicationCatalog) -> PublicationService:
    return PublicationService(catalog, AUTHORIZATION)


@pytest.fixture
def artifact(metadata: DocumentMetadata) -> DocumentArtifact:
    return build_document_artifact(metadata, (EXAMPLES / "product.md").read_bytes())


def variant(
    artifact: DocumentArtifact,
    *,
    content: bytes | None = None,
    metadata_changes: dict[str, object] | None = None,
    **fields: object,
) -> DocumentArtifact:
    metadata = DocumentMetadata.model_validate(
        artifact.metadata.model_dump() | (metadata_changes or {}) | fields
    )
    return build_document_artifact(metadata, artifact.content if content is None else content)


def test_authorized_first_publication_and_unknown_read(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    metadata = artifact.metadata
    assert service.get_revision(metadata.document_id, metadata.revision) is None
    record = service.publish(artifact, actor="publisher", now=NOW)
    assert record.publication_id
    assert record.artifact is artifact
    assert record.published_by == "publisher"
    assert record.published_at == NOW
    assert record.state is PublicationState.PUBLISHED
    assert record.withdrawn_by is None and record.withdrawn_at is None
    assert service.get_revision(metadata.document_id, metadata.revision) == record


@pytest.mark.parametrize("actor", ["intruder", "synthetic-product-owner", "synthetic-product"])
def test_owner_department_and_unknown_actor_cannot_publish(
    service: PublicationService, artifact: DocumentArtifact, actor: str
) -> None:
    with pytest.raises(PublicationDenied):
        service.publish(artifact, actor=actor, now=NOW)
    assert service.get_revision(artifact.metadata.document_id, artifact.metadata.revision) is None


def test_authorization_is_required_before_access_even_on_noop_paths(
    artifact: DocumentArtifact,
) -> None:
    class MustNotAccessCatalog:
        def get(self, identity: RevisionIdentity) -> PublicationRecord | None:
            pytest.fail("unauthorized command reached catalog")

        def compare_exchange(
            self,
            identity: RevisionIdentity,
            expected: PublicationRecord | None,
            replacement: PublicationRecord,
        ) -> bool:
            pytest.fail("unauthorized command reached mutation")

    service = PublicationService(MustNotAccessCatalog(), AUTHORIZATION)
    with pytest.raises(PublicationDenied):
        service.publish(artifact, actor="withdrawer", now=NOW)
    with pytest.raises(PublicationDenied):
        service.withdraw("synthetic", "rev", actor="publisher", now=NOW)


def test_unauthorized_retry_and_withdrawal_preserve_existing_state(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    record = service.publish(artifact, actor="publisher", now=NOW)
    identity = record.revision_identity
    for state in (PublicationState.PUBLISHED, PublicationState.WITHDRAWN):
        if state is PublicationState.WITHDRAWN:
            record = service.withdraw(
                identity.document_id, identity.revision, actor="withdrawer", now=LATER
            )
        with pytest.raises(PublicationDenied):
            service.publish(artifact, actor="intruder", now=LATER)
        with pytest.raises(PublicationDenied):
            service.withdraw(identity.document_id, identity.revision, actor="intruder", now=LATER)
        assert service.get_revision(identity.document_id, identity.revision) == record


@pytest.mark.parametrize(
    "changes", [{"visibility": "internal"}, {"status": "draft"}, {"status": "archived"}]
)
def test_nonpublic_or_unapproved_first_publication_is_rejected(
    service: PublicationService, artifact: DocumentArtifact, changes: dict[str, object]
) -> None:
    candidate = variant(artifact, metadata_changes=changes)
    with pytest.raises(ArtifactNotAdmissible):
        service.publish(candidate, actor="publisher", now=NOW)
    assert service.get_revision(candidate.metadata.document_id, candidate.metadata.revision) is None


def test_exact_retry_keeps_original_identity_actor_and_time(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    original = service.publish(artifact, actor="publisher", now=NOW)
    # Reconstructed metadata and bytes, not the same Python object.
    retry = variant(artifact)
    assert retry is not artifact
    result = service.publish(retry, actor="second-publisher", now=LATER)
    assert result == original
    assert result.publication_id == original.publication_id
    assert result.published_by == "publisher" and result.published_at == NOW


@pytest.mark.parametrize(
    "changes",
    [
        {"title": "SYNTHETIC changed title"},
        {"source_ref": "synthetic:another-source"},
        {"owner": "another-owner"},
        {"visibility": "internal"},
        {"status": "draft"},
        {"applicability": {"kind": "version_independent", "platforms": ["website"]}},
    ],
)
def test_metadata_changes_conflict_even_with_identical_digest(
    service: PublicationService, artifact: DocumentArtifact, changes: dict[str, object]
) -> None:
    original = service.publish(artifact, actor="publisher", now=NOW)
    changed = variant(artifact, metadata_changes=changes)
    assert changed.content_sha256 == artifact.content_sha256
    with pytest.raises(RevisionConflict):
        service.publish(changed, actor="publisher", now=LATER)
    assert (
        service.get_revision(artifact.metadata.document_id, artifact.metadata.revision) == original
    )


def test_changed_content_conflicts_without_overwriting(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    original = service.publish(artifact, actor="publisher", now=NOW)
    with pytest.raises(RevisionConflict):
        service.publish(
            variant(artifact, content=b"SYNTHETIC other content"), actor="publisher", now=LATER
        )
    assert (
        service.get_revision(artifact.metadata.document_id, artifact.metadata.revision) == original
    )


def test_metadata_equality_uses_validated_values_not_field_presence(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    first = service.publish(artifact, actor="publisher", now=NOW)
    payload = artifact.metadata.model_dump()
    del payload["effective_until"]
    payload["effective_from"] = artifact.metadata.effective_from.astimezone(
        timezone(timedelta(hours=2))
    )
    retry = build_document_artifact(DocumentMetadata.model_validate(payload), artifact.content)
    assert service.publish(retry, actor="publisher", now=LATER) == first


def test_applicability_tuple_order_is_part_of_explicit_metadata_equality(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    service.publish(artifact, actor="publisher", now=NOW)
    changed = variant(
        artifact,
        applicability={"kind": "version_independent", "platforms": ["website", "ios", "android"]},
    )
    with pytest.raises(RevisionConflict):
        service.publish(changed, actor="publisher", now=LATER)


def test_different_revisions_with_same_content_are_distinct(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    first = service.publish(artifact, actor="publisher", now=NOW)
    other = service.publish(variant(artifact, revision="rev-10"), actor="publisher", now=LATER)
    assert first.publication_id != other.publication_id
    assert first.artifact.content_sha256 == other.artifact.content_sha256
    assert service.get_revision(artifact.metadata.document_id, artifact.metadata.revision) == first
    assert service.get_revision(artifact.metadata.document_id, "rev-10") == other


def test_different_application_releases_coexist_without_latest_selection(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    records = []
    for revision, version in [("rev-9", "demo-1.0"), ("rev-10", "demo-2.0")]:
        candidate = variant(
            artifact,
            revision=revision,
            applicability={
                "kind": "specific_releases",
                "releases": [{"platform": "android", "version": version}],
            },
        )
        records.append(service.publish(candidate, actor="publisher", now=NOW))
    for record in records:
        identity = record.revision_identity
        assert service.get_revision(identity.document_id, identity.revision) == record
        assert record.state is PublicationState.PUBLISHED
    context = RequestContext(platform=Platform.ANDROID, version="demo-1.0")
    assert evaluate_eligibility(records[0].artifact.metadata, context, now=NOW).eligible
    assert (
        evaluate_eligibility(records[1].artifact.metadata, context, now=NOW).reason
        is EligibilityReason.VERSION_MISMATCH
    )


def test_future_effective_publication_does_not_bypass_eligibility(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    record = service.publish(variant(artifact, effective_from=LATER), actor="publisher", now=NOW)
    assert record.state is PublicationState.PUBLISHED
    assert (
        evaluate_eligibility(
            record.artifact.metadata, RequestContext(platform=Platform.IOS), now=NOW
        ).reason
        is EligibilityReason.NOT_YET_EFFECTIVE
    )


def test_withdrawal_is_idempotent_and_old_snapshots_remain_immutable(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    published = service.publish(artifact, actor="publisher", now=NOW)
    identity = published.revision_identity
    withdrawn = service.withdraw(
        identity.document_id, identity.revision, actor="withdrawer", now=LATER
    )
    assert withdrawn.state is PublicationState.WITHDRAWN
    assert withdrawn.publication_id == published.publication_id
    assert withdrawn.artifact == published.artifact
    assert withdrawn.published_at == NOW and withdrawn.published_by == "publisher"
    assert withdrawn.withdrawn_by == "withdrawer" and withdrawn.withdrawn_at == LATER
    assert (
        service.withdraw(
            identity.document_id,
            identity.revision,
            actor="second-withdrawer",
            now=LATER + timedelta(hours=1),
        )
        == withdrawn
    )
    assert service.get_revision(identity.document_id, identity.revision) == withdrawn
    assert published.state is PublicationState.PUBLISHED and published.withdrawn_at is None
    # Eligibility alone still passes; retrieval must also check current publication state.
    assert evaluate_eligibility(
        withdrawn.artifact.metadata, RequestContext(platform=Platform.IOS), now=LATER
    ).eligible


def test_in_memory_withdrawal_retains_artifact_reference(artifact: DocumentArtifact) -> None:
    service = PublicationService(InMemoryPublicationCatalog(), AUTHORIZATION)
    published = service.publish(artifact, actor="publisher", now=NOW)
    withdrawn = service.withdraw(
        artifact.metadata.document_id, artifact.metadata.revision, actor="withdrawer", now=LATER
    )
    assert withdrawn.artifact is published.artifact


def test_unknown_withdrawal_is_typed_not_found(service: PublicationService) -> None:
    with pytest.raises(RevisionNotFound):
        service.withdraw("synthetic-unknown", "rev-a", actor="withdrawer", now=NOW)
    assert service.get_revision("synthetic-unknown", "rev-a") is None


def test_delayed_retry_never_restores_and_new_revision_is_required(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    published = service.publish(artifact, actor="publisher", now=NOW)
    identity = published.revision_identity
    withdrawn = service.withdraw(
        identity.document_id, identity.revision, actor="withdrawer", now=LATER
    )
    assert service.publish(artifact, actor="publisher", now=NOW) == withdrawn
    assert service.get_revision(identity.document_id, identity.revision) == withdrawn
    new = service.publish(variant(artifact, revision="new-review"), actor="publisher", now=LATER)
    assert new.state is PublicationState.PUBLISHED
    assert new.publication_id != withdrawn.publication_id


@pytest.mark.parametrize("change_content", [True, False])
def test_withdrawn_binding_still_rejects_conflicts(
    service: PublicationService, artifact: DocumentArtifact, change_content: bool
) -> None:
    service.publish(artifact, actor="publisher", now=NOW)
    withdrawn = service.withdraw(
        artifact.metadata.document_id, artifact.metadata.revision, actor="withdrawer", now=LATER
    )
    changed = (
        variant(artifact, content=b"different")
        if change_content
        else variant(artifact, status="draft")
    )
    with pytest.raises(RevisionConflict):
        service.publish(changed, actor="publisher", now=LATER)
    assert (
        service.get_revision(artifact.metadata.document_id, artifact.metadata.revision) == withdrawn
    )


def test_returned_record_and_artifact_are_immutable(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    record = service.publish(artifact, actor="publisher", now=NOW)
    for target, name, value in [
        (record, "state", PublicationState.WITHDRAWN),
        (record, "artifact", None),
        (record.artifact, "content", b"changed"),
        (record.revision_identity, "revision", "changed"),
    ]:
        with pytest.raises(FrozenInstanceError):
            setattr(target, name, value)
    with pytest.raises(ValidationError, match="frozen"):
        field = "status"
        setattr(record.artifact.metadata, field, "draft")


@pytest.mark.parametrize("instant", [datetime(2026, 6, 1), "2026-06-01T00:00:00Z", None])
def test_bad_command_times_are_rejected_without_mutation_even_on_retries(
    service: PublicationService, artifact: DocumentArtifact, instant: object
) -> None:
    with pytest.raises(InvalidPublicationTime):
        service.publish(artifact, actor="publisher", now=cast(datetime, instant))
    assert service.get_revision(artifact.metadata.document_id, artifact.metadata.revision) is None
    published = service.publish(artifact, actor="publisher", now=NOW)
    with pytest.raises(InvalidPublicationTime):
        service.publish(artifact, actor="publisher", now=cast(datetime, instant))
    with pytest.raises(InvalidPublicationTime):
        service.withdraw(
            artifact.metadata.document_id,
            artifact.metadata.revision,
            actor="withdrawer",
            now=cast(datetime, instant),
        )
    assert (
        service.get_revision(artifact.metadata.document_id, artifact.metadata.revision) == published
    )


@pytest.mark.parametrize(
    "instant",
    [
        datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=1))),
        datetime(9999, 12, 31, 23, 59, 59, tzinfo=timezone(timedelta(hours=-1))),
    ],
    ids=["utc-underflow", "utc-overflow"],
)
@pytest.mark.parametrize("operation", ["publish", "withdraw"])
def test_unrepresentable_audit_time_is_rejected_without_mutation_or_exception_data(
    service: PublicationService,
    artifact: DocumentArtifact,
    instant: datetime,
    operation: str,
) -> None:
    metadata = artifact.metadata
    original = (
        service.publish(artifact, actor="publisher", now=NOW) if operation == "withdraw" else None
    )
    with pytest.raises(InvalidPublicationTime) as error:
        if operation == "publish":
            service.publish(artifact, actor="publisher", now=instant)
        else:
            service.withdraw(
                metadata.document_id, metadata.revision, actor="withdrawer", now=instant
            )
    assert service.get_revision(metadata.document_id, metadata.revision) == original
    assert error.value.args == (InvalidPublicationTime.message,)
    assert error.value.__context__ is None
    assert error.value.__cause__ is None
    assert not vars(error.value)
    assert not hasattr(error.value, "errors")


def test_contradictory_withdrawal_time_is_rejected_but_equal_instants_are_valid(
    service: PublicationService, artifact: DocumentArtifact
) -> None:
    original = service.publish(artifact, actor="publisher", now=NOW)
    identity = original.revision_identity
    with pytest.raises(InvalidPublicationTime):
        service.withdraw(
            identity.document_id,
            identity.revision,
            actor="withdrawer",
            now=NOW - timedelta(microseconds=1),
        )
    assert service.get_revision(identity.document_id, identity.revision) == original
    offset_now = NOW.astimezone(timezone(timedelta(hours=2)))
    withdrawn = service.withdraw(
        identity.document_id, identity.revision, actor="withdrawer", now=offset_now
    )
    assert withdrawn.withdrawn_at == NOW
    assert withdrawn.withdrawn_at.tzinfo is UTC


@pytest.mark.parametrize(
    "change",
    [
        lambda record: replace(record, published_at=datetime(2026, 6, 1)),
        lambda record: replace(record, state=PublicationState.WITHDRAWN),
        lambda record: replace(record, withdrawn_by="withdrawer", withdrawn_at=LATER),
        lambda record: replace(
            record,
            state=PublicationState.WITHDRAWN,
            withdrawn_by="withdrawer",
            withdrawn_at=datetime(2026, 6, 2),
        ),
        lambda record: replace(
            record,
            state=PublicationState.WITHDRAWN,
            withdrawn_by="withdrawer",
            withdrawn_at=NOW - timedelta(seconds=1),
        ),
    ],
)
def test_record_construction_rejects_inconsistent_audit_fields(
    service: PublicationService,
    artifact: DocumentArtifact,
    change: Callable[[PublicationRecord], PublicationRecord],
) -> None:
    original = service.publish(artifact, actor="publisher", now=NOW)
    with pytest.raises((InvalidPublicationTime, InvalidPublicationRecord)):
        change(original)


def test_permission_configuration_is_immutable_and_action_specific() -> None:
    with pytest.raises(InvalidPublicationConfiguration):
        PublicationAuthorization(cast(frozenset[str], {"publisher"}), frozenset())
    with pytest.raises(InvalidPublicationConfiguration):
        PublicationAuthorization(frozenset({" "}), frozenset())
    with pytest.raises(FrozenInstanceError):
        field = "publishers"
        setattr(AUTHORIZATION, field, frozenset({"intruder"}))


class ContendingCatalog(InMemoryPublicationCatalog):
    """Force all first reads to see absence before any contender can insert."""

    def __init__(self, participants: int) -> None:
        super().__init__()
        self._first_reads = Barrier(participants)

    def get(self, identity: RevisionIdentity) -> PublicationRecord | None:
        record = super().get(identity)
        if record is None:
            self._first_reads.wait(timeout=5)
        return record


def test_concurrent_identical_publications_create_one_binding(artifact: DocumentArtifact) -> None:
    catalog = ContendingCatalog(8)

    def publish(index: int) -> PublicationRecord:
        service = PublicationService(catalog, AUTHORIZATION)
        return service.publish(
            variant(artifact),
            actor="publisher" if index % 2 == 0 else "second-publisher",
            now=NOW + timedelta(seconds=index),
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(publish, range(8)))
    assert all(result == results[0] for result in results)
    assert len({result.publication_id for result in results}) == 1


def test_concurrent_conflicting_publications_never_overwrite_winner(
    artifact: DocumentArtifact,
) -> None:
    catalog = ContendingCatalog(8)

    def publish(index: int) -> PublicationRecord | RevisionConflict:
        service = PublicationService(catalog, AUTHORIZATION)
        candidate = variant(artifact, content=f"SYNTHETIC contender {index}".encode())
        try:
            return service.publish(candidate, actor="publisher", now=NOW)
        except RevisionConflict as error:
            return error

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(publish, range(8)))
    winners = [result for result in results if isinstance(result, PublicationRecord)]
    assert len(winners) == 1
    assert sum(isinstance(result, RevisionConflict) for result in results) == 7
    identity = winners[0].revision_identity
    assert catalog.get(identity) == winners[0]


def test_compare_exchange_rejects_stale_expected_record_and_wrong_revision(
    catalog: PublicationCatalog, service: PublicationService, artifact: DocumentArtifact
) -> None:
    original = service.publish(artifact, actor="publisher", now=NOW)
    identity = original.revision_identity
    assert not catalog.compare_exchange(identity, None, original)
    with pytest.raises(InvalidPublicationRecord):
        catalog.compare_exchange(RevisionIdentity("other", "rev"), None, original)
    withdrawn = service.withdraw(
        identity.document_id, identity.revision, actor="withdrawer", now=LATER
    )
    assert not catalog.compare_exchange(identity, original, original)
    assert catalog.get(identity) == withdrawn


def test_publication_errors_have_no_content_args_context_or_structured_payload(
    service: PublicationService, artifact: DocumentArtifact, caplog: pytest.LogCaptureFixture
) -> None:
    secret = b"SYNTHETIC_REJECTED_BODY"
    candidate = variant(artifact, content=secret)
    service.publish(candidate, actor="publisher", now=NOW)
    commands: list[Callable[[], PublicationRecord]] = [
        lambda: service.publish(candidate, actor="intruder", now=NOW),
        lambda: service.publish(
            variant(candidate, title="different"), actor="publisher", now=LATER
        ),
        lambda: service.publish(
            variant(candidate, document_id="new", visibility="internal"),
            actor="publisher",
            now=LATER,
        ),
        lambda: service.withdraw("unknown", "revision", actor="withdrawer", now=NOW),
        lambda: service.withdraw(
            candidate.metadata.document_id,
            candidate.metadata.revision,
            actor="withdrawer",
            now=NOW - timedelta(seconds=1),
        ),
    ]
    for command in commands:
        with pytest.raises(PublicationError) as error:
            command()
        assert all(type(argument) is str for argument in error.value.args)
        assert secret.decode() not in repr(error.value.args)
        assert secret.decode() not in repr(error.value)
        assert error.value.__context__ is None and error.value.__cause__ is None
        assert not vars(error.value)
        assert not hasattr(error.value, "errors")
    assert not caplog.records
    assert secret.decode() not in repr(
        service.get_revision(candidate.metadata.document_id, candidate.metadata.revision)
    )
