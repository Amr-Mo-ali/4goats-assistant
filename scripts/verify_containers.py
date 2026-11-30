"""Verify containers in an owned disposable Compose project; never clean development data."""

import argparse
import json
import os
import secrets
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]

NO_SCHEMA = """from fourgoats_assistant.bootstrap import intake
from fourgoats_assistant.modules.knowledge.contracts import CatalogSchemaError
operator = intake.IntakeOperator(
    target_category="disposable_container_verification", host="db", port=5432,
    database="fourgoats_test", user="fourgoats_test_admin", actor="publisher",
    publishers=("publisher",),
)
publications, _ = intake.compose_intake_services(operator)
try:
    publications.get_revision("absent", "revision")
except CatalogSchemaError:
    pass
else:
    raise AssertionError("schema was initialized")
"""


def verify_local_context(context: str, env: dict[str, str]) -> list[str]:
    base = ["docker", "--context", context]
    endpoint = subprocess.check_output(
        [*base, "context", "inspect", "--format", "{{json .Endpoints.docker}}"],
        env=env,
        encoding="utf8",
        timeout=15,
    )
    host = json.loads(endpoint)["Host"]
    if not host.startswith(("npipe://", "unix://")):
        raise RuntimeError("Only an explicit local Docker endpoint is allowed")
    server = subprocess.check_output(
        [*base, "version", "--format", "{{.Server.Os}}"],
        env=env,
        encoding="utf8",
        timeout=15,
    ).strip()
    if server != "linux":
        raise RuntimeError("A local Linux container engine is required")
    return base


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--context", default="desktop-linux")
    args = parser.parse_args()
    run_id = uuid4().hex
    project = "fourgoats-setup-test-" + run_id[:12]
    directory = ROOT / ".cache/containerization" / run_id
    directory.mkdir(parents=True)
    reports = directory / "reports"
    reports.mkdir()
    # Deliberately construct test configuration rather than inheriting application targets/keys.
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("FOURGOATS_", "PG")) and k not in ("DOCKER_HOST", "DOCKER_CONTEXT")
    }
    base = verify_local_context(args.context, env)
    secret = secrets.token_urlsafe(36)
    (directory / "password").write_text(secret + "\n", encoding="utf8")
    (directory / "pgpass").write_text(
        "db:5432:fourgoats_test:fourgoats_test_admin:" + secret + "\n",
        encoding="utf8",
    )
    operator = json.loads((ROOT / "containers/intake-operator.example.json").read_bytes())
    operator.update(
        target_category="disposable_container_verification",
        database="fourgoats_test",
        user="fourgoats_test_admin",
    )
    (directory / "operator.json").write_text(json.dumps(operator), encoding="utf8")
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 0))
        http_port = candidate.getsockname()[1]
    values = {
        "FOURGOATS_INPUT_BUNDLE": str(args.bundle.resolve()).replace("\\", "/"),
        "FOURGOATS_REVIEWED_INPUT": str(ROOT / "docs/source-intake").replace("\\", "/"),
        "FOURGOATS_OPERATOR_CONFIG": str(directory / "operator.json").replace("\\", "/"),
        "FOURGOATS_REPORT_DIR": str(reports).replace("\\", "/"),
        "FOURGOATS_DB_PASSWORD_FILE": str(directory / "password").replace("\\", "/"),
        "FOURGOATS_PGPASS_FILE": str(directory / "pgpass").replace("\\", "/"),
        "FOURGOATS_DB_NAME": "fourgoats_test",
        "FOURGOATS_DB_USER": "fourgoats_test_admin",
        "FOURGOATS_PG_TEST_RUN": run_id,
        "FOURGOATS_RESOURCE_OWNER": run_id,
        "FOURGOATS_RESOURCE_CATEGORY": "disposable",
        "FOURGOATS_HTTP_PORT": str(http_port),
    }
    configuration = directory / "compose.env"
    configuration.write_text(
        "\n".join(k + "=" + json.dumps(v) for k, v in values.items()) + "\n",
        encoding="utf8",
    )
    compose = [
        *base,
        "compose",
        "--env-file",
        str(configuration),
        "-p",
        project,
        "-f",
        str(ROOT / "compose.yaml"),
        "-f",
        str(ROOT / "compose.test.yaml"),
    ]
    stages = []
    counter = 0

    def run(command: list[str], timeout: int = 120) -> None:
        nonlocal counter
        counter += 1
        name = f"{counter:02d}.log"
        with (directory / name).open("w", encoding="utf8") as log:
            completed = subprocess.run(
                command,
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                check=False,
            )
        if completed.returncode:
            raise RuntimeError("Container verification command failed; inspect " + name)

    def step(name: str, command: list[str], timeout: int = 120) -> None:
        print(name, flush=True)
        run(command, timeout)
        stages.append(name)

    def read_report(name: str) -> object:
        return json.loads((reports / name).read_bytes())

    def owned_resources() -> list[tuple[str, str]]:
        found = []
        for kind in ("container", "network", "volume"):
            listing = "ps" if kind == "container" else kind
            command = (
                [*base, "ps", "-aq", "--filter", "label=com.docker.compose.project=" + project]
                if listing == "ps"
                else [
                    *base,
                    kind,
                    "ls",
                    "-q",
                    "--filter",
                    "label=com.docker.compose.project=" + project,
                ]
            )
            identifiers = subprocess.check_output(command, env=env, encoding="utf8", timeout=15)
            found.extend((kind, identity) for identity in identifiers.split())
        return found

    def cleanup() -> None:
        resources = owned_resources()
        for kind, identity in resources:
            expression = "{{json .Config.Labels}}" if kind == "container" else "{{json .Labels}}"
            labels = json.loads(
                subprocess.check_output(
                    [*base, kind, "inspect", "--format", expression, identity],
                    env=env,
                    encoding="utf8",
                    timeout=15,
                )
            )
            if labels.get("fourgoats.run_id") != run_id or labels.get("fourgoats.owner") != "setup":
                raise RuntimeError("Refusing cleanup of a resource without this run's ownership")
        errors = []
        # Attempt independent cleanup even if an earlier resource fails.
        for kind, identity in resources:
            try:
                run([*base, kind, "rm", *(["--force"] if kind == "container" else []), identity])
            except (RuntimeError, subprocess.TimeoutExpired):
                errors.append(kind)
        if errors or owned_resources():
            raise RuntimeError("Disposable resource cleanup incomplete")

    passed = False
    error = None
    try:
        if owned_resources():
            raise RuntimeError("Disposable project already exists")
        step("Compose validation", [*compose, "config", "--quiet"])
        step("Build core image", [*compose, "build", "intake"], 600)
        step("Build test image", [*compose, "build", "test"], 600)
        step(
            "Build integration image",
            [
                *base,
                "build",
                "--target",
                "integrations",
                "-t",
                "fourgoats-assistant:setup-integrations",
                ".",
            ],
            600,
        )
        step(
            "Offline integration imports",
            [
                *base,
                "run",
                "--rm",
                "--network",
                "none",
                "--label",
                "com.docker.compose.project=" + project,
                "--label",
                "fourgoats.owner=setup",
                "--label",
                "fourgoats.run_id=" + run_id,
                "fourgoats-assistant:setup-integrations",
                "python",
                "-c",
                "import groq,langfuse; "
                "from fourgoats_assistant.bootstrap.prompts import PromptConfig; "
                "assert PromptConfig().source == 'bundled'; print('SDK imports only; no clients')",
            ],
        )
        step(
            "Linux pure suite",
            [
                *compose,
                "run",
                "--rm",
                "--no-deps",
                "test",
                "python",
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "--basetemp",
                "/tmp/pure-tests",
                "--tb=short",
            ],
            180,
        )
        step(
            "Start owned PostgreSQL", [*compose, "up", "-d", "--wait", "--wait-timeout", "90", "db"]
        )
        step(
            "Core non-root and SDK-free imports",
            [
                *compose,
                "run",
                "--rm",
                "--no-deps",
                "schema",
                "python",
                "-c",
                "import os,importlib.util,fourgoats_assistant; assert os.getuid()==10001; "
                "assert fourgoats_assistant.__file__.startswith('/opt/venv/'); "
                "assert all(importlib.util.find_spec(m) is None for m in "
                "('groq','langfuse','torch','sentence_transformers')); "
                "print('core imports passed')",
            ],
        )
        for command in ("fourgoats-answer", "fourgoats-catalog-schema", "fourgoats-intake"):
            step(
                "Help " + command,
                [*compose, "run", "--rm", "--no-deps", "schema", command, "--help"],
            )
        step(
            "Optional liveness HTTP",
            [
                *compose,
                "--profile",
                "http",
                "up",
                "-d",
                "--wait",
                "--wait-timeout",
                "60",
                "http",
            ],
        )
        with urllib.request.urlopen(
            f"http://127.0.0.1:{http_port}/health/live", timeout=5
        ) as response:
            assert json.load(response) == {"status": "ok"}
        step("Stop HTTP gracefully", [*compose, "stop", "--timeout", "30", "http"])
        # Verify neither normal startup nor HTTP initialized the knowledge schema.
        step(
            "No implicit application schema",
            [
                *compose,
                "run",
                "--rm",
                "--no-deps",
                "schema",
                "python",
                "-c",
                NO_SCHEMA,
            ],
        )
        step("Source-verified dry run", [*compose, "run", "--rm", "--no-deps", "intake", "dry-run"])
        dry = read_report("dry-run.json")
        assert sum(d["status"] == "ready" for d in dry["drafts"]) == 38
        assert sum(d["status"] == "blocked" for d in dry["drafts"]) == 10
        step("Explicit schema initialization", [*compose, "run", "--rm", "--no-deps", "schema"])
        step("Schema initialization retry", [*compose, "run", "--rm", "--no-deps", "schema"])
        step(
            "Publish approved 38", [*compose, "run", "--rm", "--no-deps", "intake", "publish"], 180
        )
        publication = read_report("publish.json")
        step(
            "Retry exact publication",
            [*compose, "run", "--rm", "--no-deps", "intake", "publish"],
            180,
        )
        assert read_report("publish.json") == publication
        step(
            "Verify persisted bindings",
            [*compose, "run", "--rm", "--no-deps", "intake", "verify"],
            180,
        )
        original = read_report("verify.json")
        step("Persisted BM25 evaluation", [*compose, "run", "--rm", "--no-deps", "evaluate"], 180)
        evaluation = read_report("evaluation.json")
        reference = json.loads(
            (ROOT / "docs/source-intake/container-acceptance-reference.json").read_bytes()
        )
        assert evaluation["cases"] == reference["cases"]
        step("PostgreSQL contract suite", [*compose, "run", "--rm", "--no-deps", "test"], 600)
        step(
            "Recreate database container",
            [
                *compose,
                "up",
                "-d",
                "--no-deps",
                "--force-recreate",
                "--wait",
                "--wait-timeout",
                "90",
                "db",
            ],
        )
        step(
            "Verify persistence after recreation",
            [
                *compose,
                "run",
                "--rm",
                "--no-deps",
                "intake",
                "verify",
            ],
            180,
        )
        assert read_report("verify.json") == original
        step("Evaluate after recreation", [*compose, "run", "--rm", "--no-deps", "evaluate"], 180)
        assert read_report("evaluation.json") == evaluation
        passed = True
    except (
        RuntimeError,
        subprocess.SubprocessError,
        OSError,
        ValueError,
        AssertionError,
    ) as failure:
        error = type(failure).__name__
        print("Verification failed; inspect numbered logs in " + str(directory), file=sys.stderr)
    finally:
        try:
            cleanup()
            cleaned = True
        except (RuntimeError, subprocess.SubprocessError, OSError, ValueError) as failure:
            cleaned = False
            error = error or type(failure).__name__
        result = {
            "passed": passed and cleaned,
            "project": project,
            "run_id": run_id,
            "target_category": "disposable_container_verification",
            "stages": stages,
            "resources_cleaned": cleaned,
            "error_type": error,
            "provider_export_requests": 0,
        }
        (directory / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
        print(json.dumps(result), flush=True)
    return 0 if passed and cleaned else 1


if __name__ == "__main__":
    raise SystemExit(main())
