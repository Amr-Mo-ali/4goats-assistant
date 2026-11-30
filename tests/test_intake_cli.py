"""Operator boundaries preserve explicit targeting, immutable imports and sanitized errors."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from fourgoats_assistant.bootstrap import intake
from fourgoats_assistant.entrypoints import intake_cli
from fourgoats_assistant.modules.knowledge.api import (
    ChunkIngestionService,
    import_reviewed_intake,
    prepare_intake_plan,
)
from fourgoats_assistant.modules.knowledge.contracts import CatalogStorageError
from fourgoats_assistant.modules.knowledge.intake_contracts import IntakeBlocked
from tests.test_curated_intake import DIRECTORY, approved_inputs, services

OPERATOR = {
    "target_category": "local_development_intake",
    "host": "db",
    "port": 5432,
    "database": "fourgoats_intake",
    "user": "fourgoats_intake_admin",
    "actor": "local-intake-publisher",
    "publishers": ["local-intake-publisher"],
}


def arguments(tmp_path: Path, operation: str) -> list[str]:
    return [
        "--bundle",
        str(tmp_path / "bundle"),
        "--manifest",
        str(DIRECTORY / "curated-corpus.json"),
        "--approval-plan",
        str(DIRECTORY / "publication-plan.json"),
        "--operator-config",
        str(tmp_path / "operator.json"),
        "--report-dir",
        str(tmp_path / "reports"),
        operation,
    ]


def test_dry_run_does_not_load_operator_or_construct_storage(tmp_path, monkeypatch):
    readiness = {"published": 0, "database_access": False, "drafts": []}
    monkeypatch.setattr(intake_cli, "dry_run", lambda *args: readiness)
    construct = MagicMock(side_effect=AssertionError("storage must stay untouched"))
    monkeypatch.setattr(intake_cli, "compose_intake_services", construct)
    assert intake_cli.main(arguments(tmp_path, "dry-run")) == 0
    assert json.loads((tmp_path / "reports/dry-run.json").read_bytes()) == readiness
    construct.assert_not_called()
    assert not (tmp_path / "operator.json").exists()


@pytest.mark.parametrize(
    "changed",
    ["PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE"],
)
def test_target_overrides_fail_before_adapter_construction(monkeypatch, changed):
    operator = intake.IntakeOperator.model_validate(OPERATOR)
    for name in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in {
        "PGHOST": "db",
        "PGPORT": "5432",
        "PGDATABASE": "fourgoats_intake",
        "PGUSER": "fourgoats_intake_admin",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(changed, "other")
    construct = MagicMock()
    monkeypatch.setattr(intake, "PostgresPublicationCatalog", construct)
    with pytest.raises(IntakeBlocked, match="operator_target_mismatch"):
        intake.compose_intake_services(operator)
    construct.assert_not_called()


def test_remote_or_unclassified_target_is_rejected():
    for change in ({"host": "production"}, {"target_category": "production"}):
        with pytest.raises(ValidationError):
            intake.IntakeOperator.model_validate(OPERATOR | change)


def test_cli_publish_uses_frozen_plan_and_configured_actor(
    tmp_path, monkeypatch, publication_catalog
):
    manifest, _ = approved_inputs()
    (tmp_path / "operator.json").write_text(json.dumps(OPERATOR), encoding="utf8")
    calls = []
    monkeypatch.setattr(intake_cli, "dry_run", lambda *args: {})
    monkeypatch.setattr(intake_cli, "load_verified_intake", lambda *args: manifest)
    publications, ingestion = services(publication_catalog)
    # The test services deliberately trust publisher, independently of owner metadata.
    operator = OPERATOR | {"actor": "publisher", "publishers": ["publisher"]}
    (tmp_path / "operator.json").write_text(json.dumps(operator), encoding="utf8")

    def compose(config):
        calls.append(config.actor)
        return publications, ingestion

    monkeypatch.setattr(intake_cli, "compose_intake_services", compose)
    assert intake_cli.main(arguments(tmp_path, "publish")) == 0
    before = (tmp_path / "reports/publish.json").read_bytes()
    assert intake_cli.main(arguments(tmp_path, "publish")) == 0
    assert (tmp_path / "reports/publish.json").read_bytes() == before
    report = json.loads(before)
    assert len(report["documents"]) == 38
    assert report["owner"] == "Amr Mohamed" and calls == ["publisher", "publisher"]


def test_verification_checks_persisted_bindings_without_printing_content(publication_catalog):
    manifest, plan = approved_inputs()
    publications, ingestion = services(publication_catalog)
    now = max(a.metadata.effective_from for a in plan.approvals)
    import_reviewed_intake(
        manifest,
        plan,
        publications,
        ingestion,
        intake.CORPUS_CONFIG,
        actor="publisher",
        now=now,
    )
    artifacts = prepare_intake_plan(manifest, plan)
    receipts = {
        publications.get_revision(
            a.metadata.document_id, a.metadata.revision
        ).revision_identity: ingestion.ingest(
            publications.get_revision(
                a.metadata.document_id, a.metadata.revision
            ).revision_identity,
            intake.CORPUS_CONFIG,
            now=now,
        )
        for a in artifacts
    }
    stored_reader = MagicMock(spec=ChunkIngestionService)
    stored_reader.read_eligible_chunk_set.side_effect = lambda identity, *args, **kwargs: receipts[
        identity
    ]
    ingestion = stored_reader
    report = intake.verify_intake(artifacts, publications, ingestion, now=now)
    assert len(report) == 38
    assert all("content" not in row and "chunk_ids" in row for row in report)
    publications.withdraw(
        report[0]["document_id"], report[0]["revision"], actor="withdrawer", now=now
    )
    with pytest.raises(IntakeBlocked, match="persisted_publication_mismatch"):
        intake.verify_intake(artifacts, publications, ingestion, now=now)


def test_publish_failure_is_sanitized_and_does_not_claim_rollback(tmp_path, monkeypatch, capsys):
    manifest, _ = approved_inputs()
    (tmp_path / "operator.json").write_text(json.dumps(OPERATOR), encoding="utf8")
    monkeypatch.setattr(intake_cli, "dry_run", lambda *args: {})
    monkeypatch.setattr(intake_cli, "load_verified_intake", lambda *args: manifest)
    monkeypatch.setattr(
        intake_cli, "compose_intake_services", MagicMock(side_effect=CatalogStorageError())
    )
    assert intake_cli.main(arguments(tmp_path, "publish")) == 1
    error = capsys.readouterr().err
    assert "Partial or uncertain writes" in error
    assert "CatalogStorageError" in error and "Traceback" not in error
