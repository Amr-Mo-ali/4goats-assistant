"""Canonical ownership, same-object compatibility, and executable dependency boundaries."""

import ast
import importlib
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest

PUBLICATION_DOMAIN = (
    "PublicationError",
    "PublicationDenied",
    "ArtifactNotAdmissible",
    "RevisionConflict",
    "RevisionNotFound",
    "InvalidPublicationTime",
    "InvalidPublicationRecord",
    "InvalidPublicationConfiguration",
    "PublicationAction",
    "PublicationAuthorization",
    "RevisionIdentity",
    "PublicationState",
    "PublicationRecord",
)


@pytest.mark.parametrize(
    "legacy, canonical, symbols",
    [
        (
            "document_metadata",
            "modules.knowledge._domain.documents.metadata",
            (
                "NonblankText",
                "Timestamp",
                "Platform",
                "Visibility",
                "LifecycleStatus",
                "ApplicationRelease",
                "VersionIndependent",
                "SpecificReleases",
                "DocumentMetadata",
            ),
        ),
        (
            "document_artifact",
            "modules.knowledge._domain.documents.artifact",
            (
                "DEFAULT_MAX_CONTENT_BYTES",
                "DocumentArtifact",
                "build_document_artifact",
            ),
        ),
        (
            "document_eligibility",
            "modules.knowledge._domain.documents.eligibility",
            (
                "RequestContext",
                "EligibilityReason",
                "EligibilityDecision",
                "evaluate_eligibility",
            ),
        ),
        ("publication", "modules.knowledge._domain.publication", PUBLICATION_DOMAIN),
        (
            "publication",
            "modules.knowledge._application.publication",
            ("PublicationCatalog", "PublicationService"),
        ),
    ],
)
def test_legacy_paths_export_the_canonical_objects(
    legacy: str, canonical: str, symbols: tuple[str, ...]
) -> None:
    old = importlib.import_module("fourgoats_assistant." + legacy)
    new = importlib.import_module("fourgoats_assistant." + canonical)
    for name in symbols:
        assert getattr(old, name) is getattr(new, name), name


def test_known_private_policy_paths_alias_the_supported_operations() -> None:
    from fourgoats_assistant import document_chunking, publication
    from fourgoats_assistant.modules.knowledge.contracts import normalize_publication_time
    from fourgoats_assistant.shared.identity import deterministic_identity

    assert document_chunking._identity is deterministic_identity
    assert publication._audit_time is normalize_publication_time


@pytest.mark.parametrize(
    "module",
    [
        "modules.knowledge._domain.documents.metadata",
        "modules.knowledge._domain.documents.artifact",
        "modules.knowledge._domain.documents.eligibility",
        "modules.knowledge._domain.publication",
        "shared.identity",
        "modules.knowledge._application.publication",
    ],
)
def test_canonical_owners_run_without_implementations_or_legacy_facades(module: str) -> None:
    code = dedent("""
        import importlib
        import importlib.abc
        import sys

        allowed = ("fourgoats_assistant.modules", "fourgoats_assistant.shared")
        application = "._application." in sys.argv[1]
        if application:
            allowed += ("fourgoats_assistant.modules.knowledge",)
        forbidden = ("fastapi", "psycopg", "groq", "httpx", "langfuse", "opentelemetry",
                     "torch", "sentence_transformers")
        class RejectImplementations(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if any(fullname == p or fullname.startswith(p + ".") for p in forbidden):
                    raise AssertionError("Unexpected SDK: " + fullname)
                if not application and any(x in fullname for x in (
                    "._application.", "._adapters.", ".ports", ".api", ".observability",
                    ".bootstrap", ".entrypoints",
                )):
                    raise AssertionError("Domain imported implementation: " + fullname)
                if fullname.startswith("fourgoats_assistant.") and not any(
                    fullname == p or fullname.startswith(p + ".") for p in allowed
                ):
                    raise AssertionError("Unexpected noncanonical dependency: " + fullname)
        sys.meta_path.insert(0, RejectImplementations())
        importlib.import_module("fourgoats_assistant." + sys.argv[1])
        assert not any(n == p or n.startswith(p + ".") for n in sys.modules for p in forbidden)
        if application:
            from datetime import UTC, datetime
            from fourgoats_assistant.modules.knowledge._application.publication import (
                PublicationService,
            )
            from fourgoats_assistant.modules.knowledge._domain.publication import (
                PublicationAuthorization, PublicationState, PublicationDenied,
            )
            from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
                DocumentMetadata,
            )
            from fourgoats_assistant.modules.knowledge._domain.documents.artifact import (
                build_document_artifact,
            )
            class Catalog:
                def __init__(self): self.records = {}
                def get(self, identity): return self.records.get(identity)
                def compare_exchange(self, identity, expected, replacement):
                    if self.records.get(identity) != expected: return False
                    self.records[identity] = replacement
                    return True
            metadata = DocumentMetadata.model_validate({
                "schema_version": "1", "document_id": "synthetic", "revision": "rev-a",
                "title": "Synthetic", "department": "test", "owner": "test", "language": "en",
                "visibility": "public", "status": "approved", "source_ref": "synthetic:test",
                "applicability": {"kind": "version_independent", "platforms": ["android"]},
                "effective_from": "2026-01-01T00:00:00Z",
            })
            artifact = build_document_artifact(metadata, b"synthetic content")
            now = datetime(2026, 6, 1, tzinfo=UTC)
            service = PublicationService(Catalog(), PublicationAuthorization(
                frozenset({"publisher"}), frozenset({"withdrawer"})))
            published = service.publish(artifact, actor="publisher", now=now)
            assert service.publish(artifact, actor="publisher", now=now) is published
            withdrawn = service.withdraw("synthetic", "rev-a", actor="withdrawer", now=now)
            assert withdrawn.state is PublicationState.WITHDRAWN
            assert service.publish(artifact, actor="publisher", now=now) is withdrawn
            try: service.publish(artifact, actor="untrusted", now=now)
            except PublicationDenied: pass
            else: raise AssertionError("Retry skipped authorization")
    """)
    result = subprocess.run(
        [sys.executable, "-B", "-c", code, module],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_package_initializers_do_not_eagerly_import_domain_or_publication_code() -> None:
    code = """import sys
import fourgoats_assistant.modules.knowledge._domain.documents
import fourgoats_assistant.application.publication
assert 'fourgoats_assistant.modules.knowledge._domain.documents.metadata' not in sys.modules
assert 'fourgoats_assistant.modules.knowledge._domain.publication' not in sys.modules
assert 'fourgoats_assistant.modules.knowledge._application.publication' not in sys.modules
assert 'pydantic' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode == 0, result.stderr


def test_internal_callers_use_canonical_document_publication_and_policy_imports() -> None:
    root = Path(__file__).resolve().parents[1]
    legacy = {
        "fourgoats_assistant." + name
        for name in (
            "document_metadata",
            "document_artifact",
            "document_eligibility",
            "publication",
        )
    }
    violations = []
    for directory in ("src", "scripts", "tests", "examples"):
        for path in (root / directory).rglob("*.py"):
            if path == root / "src/fourgoats_assistant/document_chunking.py":
                continue  # The supported legacy private alias is a compatibility export.
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and (
                    node.module in legacy
                    or any(a.name in ("_identity", "_audit_time") for a in node.names)
                ):
                    violations.append(f"{path.relative_to(root)}:{node.lineno}")
    assert not violations, violations
