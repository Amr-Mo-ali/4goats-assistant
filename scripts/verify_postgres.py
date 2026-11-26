"""Own a disposable PostgreSQL 17.11 instance, run tests, restart, then clean it up."""

import argparse
import getpass
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg

from fourgoats_assistant.chunk_ingestion import ChunkIngestionService, SourceUnavailable
from fourgoats_assistant.document_artifact import build_document_artifact
from fourgoats_assistant.document_chunking import ChunkingConfig
from fourgoats_assistant.document_eligibility import RequestContext
from fourgoats_assistant.document_metadata import DocumentMetadata, Platform
from fourgoats_assistant.postgres_catalog import (
    CatalogStorageError,
    PostgresPublicationCatalog,
)
from fourgoats_assistant.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.postgres_schema import initialize_schema
from fourgoats_assistant.publication import (
    PublicationAuthorization,
    PublicationRecord,
    PublicationService,
    RevisionIdentity,
)

IMAGE = "postgres:17.11-bookworm"
VERSION = "17.11"
ROOT = Path(__file__).resolve().parents[1]
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def command(arguments: list[str], *, env: dict[str, str], timeout: int = 30) -> str:
    # Daemon descendants can inherit pipe handles on Windows and delay EOF forever.
    # A file-backed sink bounds the command by process exit instead of pipe closure.
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as output:
        subprocess.run(
            arguments,
            env=env,
            cwd=ROOT,
            stdout=output,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=timeout,
            creationflags=FLAGS,
        )
        output.seek(0)
        return output.read().strip()


def cleanup_docker(name: str, run_id: str, env: dict[str, str], *, volume: bool) -> None:
    """Recover even from a lost creation acknowledgement; never remove unowned resources."""
    if volume:
        names = command(["docker", "volume", "ls", "--format", "{{.Name}}"], env=env)
        if name not in names.splitlines():
            return
        owner = command(
            [
                "docker",
                "volume",
                "inspect",
                "--format",
                '{{index .Labels "fourgoats.test_run"}}',
                name,
            ],
            env=env,
        )
        remove = ["docker", "volume", "rm", name]
    else:
        names = command(["docker", "ps", "--all", "--format", "{{.Names}}"], env=env)
        if name not in names.splitlines():
            return
        owner = command(
            [
                "docker",
                "inspect",
                "--format",
                '{{index .Config.Labels "fourgoats.test_run"}}',
                name,
            ],
            env=env,
        )
        remove = ["docker", "rm", "--force", name]
    if owner != run_id:
        raise RuntimeError("refusing to remove a resource not owned by this run")
    command(remove, env=env)


def _attempt_cleanup(resource: str, action: Callable[[], None]) -> bool:
    try:
        action()
    except Exception:
        # This orchestration boundary reports every failure and continues independent cleanup.
        # Do not print exception arguments, command output, environment, or credentials.
        print("PostgreSQL cleanup FAILED for task-owned " + resource + ".", file=sys.stderr)
        return False
    return True


def _remove_owned_directory(owned: Path, cache: Path) -> None:
    target = owned.resolve()
    cache_root = cache.resolve()
    if (
        target != owned
        or target.parent != cache_root
        or not cache_root.is_relative_to(ROOT.resolve())
        or not target.name.startswith("pg03c-")
    ):
        raise RuntimeError("refusing to remove a directory outside this run's workspace cache")
    shutil.rmtree(target)


def probe_persistence(env: dict[str, str], *, after_restart: bool) -> tuple[object, ...]:
    def connect() -> psycopg.Connection[tuple[object, ...]]:
        from fourgoats_assistant.postgres_catalog import connect_from_env

        return connect_from_env()

    schema = "fg03c_restart_" + env["FOURGOATS_PG_TEST_RUN"][:16]
    catalog = PostgresPublicationCatalog(connect, schema=schema)
    service = PublicationService(
        catalog,
        PublicationAuthorization(frozenset({"test-publisher"}), frozenset({"test-withdrawer"})),
    )
    chunk_store = PostgresChunkSetCatalog(catalog)
    ingestion = ChunkIngestionService(chunk_store)
    config = ChunkingConfig(80, 20)
    with connect() as connection:
        for setting in ("fsync", "synchronous_commit", "full_page_writes"):
            row = connection.execute("SELECT current_setting(%s)", (setting,)).fetchone()
            if row != ("on",):
                raise RuntimeError("normal PostgreSQL durability settings are required")
    metadata = DocumentMetadata.model_validate_json(
        (ROOT / "examples/documents/product.metadata.json").read_bytes()
    )
    source = (ROOT / "examples/documents/product.md").read_bytes()
    at = datetime(2026, 6, 1, tzinfo=UTC)
    if not after_restart:
        initialize_schema(catalog)
        for revision in ("restart-published", "restart-withdrawn"):
            data = DocumentMetadata.model_validate(metadata.model_dump() | {"revision": revision})
            service.publish(build_document_artifact(data, source), actor="test-publisher", now=at)
            ingestion.ingest(RevisionIdentity(metadata.document_id, revision), config, now=at)
        service.withdraw(
            metadata.document_id,
            "restart-withdrawn",
            actor="test-withdrawer",
            now=at + timedelta(hours=1),
        )
    records: list[PublicationRecord] = []
    for revision, state in (("restart-published", "published"), ("restart-withdrawn", "withdrawn")):
        record = service.get_revision(metadata.document_id, revision)
        if record is None or record.state.value != state or record.artifact.content != source:
            raise RuntimeError("restart persistence check failed")
        if record.published_by != "test-publisher" or record.published_at != at:
            raise RuntimeError("restart audit check failed")
        if state == "withdrawn" and (
            record.withdrawn_by != "test-withdrawer"
            or record.withdrawn_at != at + timedelta(hours=1)
        ):
            raise RuntimeError("restart withdrawal audit check failed")
        records.append(record)
    published = RevisionIdentity(metadata.document_id, "restart-published")
    withdrawn = RevisionIdentity(metadata.document_id, "restart-withdrawn")
    receipt = ingestion.read_eligible_chunk_set(
        published, config.configuration_id, RequestContext(platform=Platform.ANDROID), now=at
    )
    if receipt.ingested_at != at:
        raise RuntimeError("restart ingestion audit check failed")
    for chunk in receipt.chunk_set.chunks:
        if source[chunk.start_byte : chunk.end_byte].decode("utf-8") != chunk.text:
            raise RuntimeError("restart chunk lineage check failed")
    try:
        ingestion.read_eligible_chunk_set(
            withdrawn, config.configuration_id, RequestContext(platform=Platform.ANDROID), now=at
        )
    except SourceUnavailable:
        pass
    else:
        raise RuntimeError("withdrawn chunks became available after restart")
    retained = catalog._run(
        lambda connection: chunk_store._load(connection, withdrawn, config.configuration_id)
    )
    if retained is None or not retained.chunks:
        raise RuntimeError("restart lost retained withdrawn chunks")
    return (*records, receipt, retained)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--native-bin", type=Path, help="Use installed PostgreSQL 17.11 binaries instead of Docker."
    )
    parser.add_argument(
        "--evaluate-retrieval",
        action="store_true",
        help="Run synthetic persisted retrieval evaluation and write its report.",
    )
    parser.add_argument(
        "--compare-semantic",
        action="store_true",
        help="Run the cached E5 comparison; requires semantic dependencies and pinned weights.",
    )
    parser.add_argument(
        "--evaluate-answers-live",
        action="store_true",
        help="Opt in to at most 20 live Groq calls on synthetic persisted sources.",
    )
    parser.add_argument("--answer-backend", choices=("bm25", "e5"))
    parser.add_argument("--answer-project-env", action="store_true")
    args = parser.parse_args()
    if args.evaluate_answers_live and args.answer_backend is None:
        parser.error("live answer evaluation requires an explicit --answer-backend")
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    if not cache.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError("workspace cache must not resolve outside the project")
    run_id = uuid4().hex
    env = os.environ.copy()
    # Do not inherit a service definition, DSN, or libpq options targeting another server.
    for key in tuple(env):
        if key.startswith("PG"):
            del env[key]
    env.update(
        PGHOST="127.0.0.1",
        PGDATABASE="postgres",
        PGPASSWORD=secrets.token_urlsafe(32),
        PGCONNECT_TIMEOUT="5",
        FOURGOATS_PG_TEST_RUN=run_id,
    )
    name = "fourgoats-pg03c-" + run_id
    created_container = False
    created_volume = False
    started_native = False
    stage = "runtime availability"
    result_code = 1
    cleanup_failed = False
    remove_directory = True
    # Manual ownership avoids automatic deletion when native shutdown is not confirmed.
    temporary = tempfile.mkdtemp(prefix="pg03c-", dir=cache)
    owned = Path(temporary).resolve()
    try:
        if not owned.is_relative_to(cache.resolve()):
            raise RuntimeError("test resource path escaped the workspace cache")
        data = owned / "data"
        try:
            options = (
                "-c fsync=on -c synchronous_commit=on -c full_page_writes=on "
                "-c log_error_verbosity=terse -c log_min_error_statement=panic "
                "-c log_parameter_max_length_on_error=0 -c fourgoats.test_run=" + run_id
            )
            if args.native_bin is not None:
                binaries = args.native_bin.resolve()
                suffix = ".exe" if os.name == "nt" else ""
                pg_ctl = str(binaries / ("pg_ctl" + suffix))
                version = command([str(binaries / ("postgres" + suffix)), "--version"], env=env)
                if not version.endswith(" " + VERSION):
                    raise RuntimeError("native PostgreSQL version must match 17.11")
                env["PGUSER"] = getpass.getuser()
                password_file = owned / "password"
                password_file.write_text(env["PGPASSWORD"], encoding="utf-8")
                password_file.chmod(0o600)
                stage = "initialize task-owned native cluster"
                started_native = True
                command(
                    [
                        str(binaries / ("initdb" + suffix)),
                        "-D",
                        str(data),
                        "--encoding=UTF8",
                        "--auth=scram-sha-256",
                        "--pwfile=" + str(password_file),
                    ],
                    env=env,
                )
                with socket.socket() as reservation:
                    reservation.bind(("127.0.0.1", 0))
                    env["PGPORT"] = str(reservation.getsockname()[1])
                server_options = "-h 127.0.0.1 -p " + env["PGPORT"] + " " + options
                stage = "start task-owned native cluster"
                command(
                    [
                        pg_ctl,
                        "-D",
                        str(data),
                        "-l",
                        str(owned / "server.log"),
                        "-w",
                        "-t",
                        "20",
                        "-o",
                        server_options,
                        "start",
                    ],
                    env=env,
                )
            else:
                command(["docker", "info"], env=env, timeout=10)
                env["PGUSER"] = "postgres"
                env_file = owned / "container.env"
                env_file.write_text(
                    "POSTGRES_PASSWORD=" + env["PGPASSWORD"] + "\n", encoding="utf-8"
                )
                env_file.chmod(0o600)
                stage = "create task-owned Docker resources"
                created_volume = True
                command(
                    ["docker", "volume", "create", "--label", "fourgoats.test_run=" + run_id, name],
                    env=env,
                )
                created_container = True
                command(
                    [
                        "docker",
                        "run",
                        "--detach",
                        "--name",
                        name,
                        "--label",
                        "fourgoats.test_run=" + run_id,
                        "--env-file",
                        str(env_file),
                        "--publish",
                        "127.0.0.1::5432",
                        "--mount",
                        "type=volume,source=" + name + ",target=/var/lib/postgresql/data",
                        IMAGE,
                        *options.split(),
                    ],
                    env=env,
                    timeout=120,
                )
                binding = command(["docker", "port", name, "5432/tcp"], env=env)
                env["PGPORT"] = binding.rsplit(":", 1)[1]
            os.environ.update(
                {
                    key: value
                    for key, value in env.items()
                    if key.startswith("PG") or key == "FOURGOATS_PG_TEST_RUN"
                }
            )
            for key in tuple(os.environ):
                if key.startswith("PG") and key not in env:
                    del os.environ[key]
            # Each connection has a five-second bound; pg_ctl/Docker readiness has an outer bound.
            stage = "database readiness"
            import time

            deadline = time.monotonic() + 30
            while True:
                try:
                    with psycopg.connect(connect_timeout=2) as connection:
                        if connection.execute(
                            "SELECT current_setting('fourgoats.test_run')"
                        ).fetchone() == (run_id,):
                            break
                except psycopg.Error:
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError("task-owned PostgreSQL did not become ready")
                # Readiness polling only; concurrency tests use barriers/events, never sleeps.
                time.sleep(0.1)
            stage = "PostgreSQL integration tests"
            print(
                "Task-owned PostgreSQL is ready; running shared and integration tests.", flush=True
            )
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "--tb=short",
                    "--postgres",
                    "tests/test_publication.py",
                    "tests/postgres",
                ],
                cwd=ROOT,
                env=env,
                timeout=180,
                check=False,
            )
            if result.returncode:
                result_code = result.returncode
            else:
                if args.evaluate_retrieval:
                    stage = "synthetic retrieval evaluation"
                    command(
                        [
                            sys.executable,
                            "-m",
                            "scripts.retrieval_evaluation",
                            "--postgres",
                            "--output",
                            "docs/retrieval-evaluation-step05a.md",
                        ],
                        env=env,
                        timeout=60,
                    )
                    print("Synthetic persisted retrieval evaluation completed; report written.")
                if args.compare_semantic:
                    stage = "real local semantic comparison"
                    command(
                        [sys.executable, "-m", "scripts.semantic_comparison"], env=env, timeout=180
                    )
                    print("Real local semantic comparison completed; report written.")
                if args.evaluate_answers_live:
                    stage = "live synthetic answer evaluation"
                    arguments = [
                        sys.executable,
                        "-m",
                        "scripts.answer_evaluation",
                        "--live",
                        "--backend",
                        args.answer_backend,
                        "--max-calls",
                        "20",
                    ]
                    if args.answer_project_env:
                        arguments.append("--project-env")
                    command(arguments, env=env, timeout=900)
                    print("Live synthetic answer evaluation completed; report written.")
                stage = "restart persistence"
                before_restart = probe_persistence(env, after_restart=False)
                if args.native_bin is not None:
                    command([pg_ctl, "-D", str(data), "-w", "-t", "20", "restart"], env=env)
                else:
                    command(["docker", "restart", "--time", "15", name], env=env)
                after_restart = probe_persistence(env, after_restart=True)
                if after_restart != before_restart:
                    raise RuntimeError("restart changed the complete persisted publication records")
                print(
                    "PostgreSQL 17.11: restart retained published and withdrawn records "
                    "and original audit fields."
                )
                print("Durability settings: fsync, synchronous_commit, full_page_writes are on.")
                print(
                    "Restart retained chunk sets and audit fields; "
                    "withdrawn chunks remain unavailable."
                )
                result_code = 0
        except (
            OSError,
            subprocess.SubprocessError,
            RuntimeError,
            CatalogStorageError,
            psycopg.Error,
        ):
            print(
                "PostgreSQL verification FAILED at stage: "
                + stage
                + ". No fake or skipped database result was substituted.",
                file=sys.stderr,
            )
            result_code = 1
        finally:
            if started_native:

                def stop_native() -> None:
                    command(
                        [pg_ctl, "-D", str(data), "-w", "-t", "20", "stop", "-m", "fast"], env=env
                    )

                if not _attempt_cleanup("native server", stop_native):
                    cleanup_failed = True
                    remove_directory = False
                    print(
                        "Native test directory retained because server shutdown was not confirmed.",
                        file=sys.stderr,
                    )
            if created_container:
                if not _attempt_cleanup(
                    "container", lambda: cleanup_docker(name, run_id, env, volume=False)
                ):
                    cleanup_failed = True
            if created_volume:
                if not _attempt_cleanup(
                    "volume", lambda: cleanup_docker(name, run_id, env, volume=True)
                ):
                    cleanup_failed = True
    finally:
        if remove_directory:
            if not _attempt_cleanup(
                "temporary directory", lambda: _remove_owned_directory(owned, cache)
            ):
                cleanup_failed = True
    if cleanup_failed and result_code == 0:
        result_code = 1
    return result_code


if __name__ == "__main__":
    raise SystemExit(main())
