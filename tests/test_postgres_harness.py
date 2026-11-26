import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import psycopg
import pytest

from scripts import verify_postgres


def mock_verification(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, returncode: int = 0
) -> MagicMock:
    monkeypatch.setattr(verify_postgres, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["verify_postgres.py"])
    monkeypatch.setattr(os, "environ", os.environ.copy())
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.execute.return_value.fetchone.side_effect = lambda: (
        os.environ["FOURGOATS_PG_TEST_RUN"],
    )
    monkeypatch.setattr(psycopg, "connect", lambda **kwargs: connection)
    monkeypatch.setattr(verify_postgres, "probe_persistence", lambda *args, **kwargs: ())
    run = MagicMock(return_value=subprocess.CompletedProcess(["pytest"], returncode))
    monkeypatch.setattr(subprocess, "run", run)
    return run


def mock_docker_command(arguments: list[str], *, env: dict[str, str], timeout: int = 30) -> str:
    return "127.0.0.1:54321" if "port" in arguments else ""


@pytest.mark.parametrize("evaluation_fails", [False, True])
def test_retrieval_evaluation_uses_module_and_preserves_cleanup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, evaluation_fails: bool
) -> None:
    mock_verification(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["verify_postgres.py", "--evaluate-retrieval"])
    evaluations: list[list[str]] = []
    cleaned: list[bool] = []

    def command(arguments: list[str], *, env: dict[str, str], timeout: int = 30) -> str:
        if "scripts.retrieval_evaluation" in arguments:
            assert arguments[1:3] == ["-m", "scripts.retrieval_evaluation"]
            assert "--postgres" in arguments
            evaluations.append(arguments)
            if evaluation_fails:
                raise subprocess.CalledProcessError(1, arguments)
        return mock_docker_command(arguments, env=env, timeout=timeout)

    def cleanup(name: str, run_id: str, env: dict[str, str], *, volume: bool) -> None:
        cleaned.append(volume)

    monkeypatch.setattr(verify_postgres, "command", command)
    monkeypatch.setattr(verify_postgres, "cleanup_docker", cleanup)
    assert verify_postgres.main() == (1 if evaluation_fails else 0)
    assert len(evaluations) == 1 and cleaned == [False, True]


@pytest.mark.parametrize("comparison_fails", [False, True])
def test_semantic_comparison_is_explicit_and_failure_keeps_cleanup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, comparison_fails: bool
) -> None:
    mock_verification(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["verify_postgres.py", "--compare-semantic"])
    comparisons: list[list[str]] = []
    cleaned: list[bool] = []

    def command(arguments: list[str], *, env: dict[str, str], timeout: int = 30) -> str:
        if "scripts.semantic_comparison" in arguments:
            assert arguments[1:3] == ["-m", "scripts.semantic_comparison"]
            comparisons.append(arguments)
            if comparison_fails:
                raise subprocess.CalledProcessError(1, arguments)
        return mock_docker_command(arguments, env=env, timeout=timeout)

    def cleanup(name: str, run_id: str, env: dict[str, str], *, volume: bool) -> None:
        cleaned.append(volume)

    monkeypatch.setattr(verify_postgres, "command", command)
    monkeypatch.setattr(verify_postgres, "cleanup_docker", cleanup)
    assert verify_postgres.main() == (1 if comparison_fails else 0)
    assert len(comparisons) == 1 and cleaned == [False, True]


@pytest.mark.parametrize("evaluation_fails", [False, True])
def test_live_answer_evaluation_is_opt_in_capped_and_preserves_cleanup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, evaluation_fails: bool
) -> None:
    mock_verification(monkeypatch, tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["verify_postgres.py", "--evaluate-answers-live", "--answer-backend", "bm25"]
    )
    evaluations: list[list[str]] = []
    cleaned: list[bool] = []

    def command(arguments: list[str], *, env: dict[str, str], timeout: int = 30) -> str:
        if "scripts.answer_evaluation" in arguments:
            evaluations.append(arguments)
            assert arguments[-4:] == ["--backend", "bm25", "--max-calls", "20"]
            assert "--live" in arguments
            if evaluation_fails:
                raise subprocess.CalledProcessError(1, arguments)
        return mock_docker_command(arguments, env=env, timeout=timeout)

    monkeypatch.setattr(verify_postgres, "command", command)
    monkeypatch.setattr(
        verify_postgres,
        "cleanup_docker",
        lambda name, run_id, env, *, volume: cleaned.append(volume),
    )
    assert verify_postgres.main() == (1 if evaluation_fails else 0)
    assert len(evaluations) == 1 and cleaned == [False, True]


@pytest.mark.parametrize("returncode", [0, 7])
@pytest.mark.parametrize("volume_fails", [False, True])
def test_finalizer_attempts_both_resources_and_preserves_failure_status(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    returncode: int,
    volume_fails: bool,
) -> None:
    mock_verification(monkeypatch, tmp_path, returncode=returncode)
    monkeypatch.setattr(verify_postgres, "command", mock_docker_command)
    attempted: list[str] = []

    def cleanup(name: str, run_id: str, env: dict[str, str], *, volume: bool) -> None:
        attempted.append("volume" if volume else "container")
        if not volume or volume_fails:
            raise RuntimeError("SYNTHETIC_PRIVATE_CLEANUP_DIAGNOSTIC")

    monkeypatch.setattr(verify_postgres, "cleanup_docker", cleanup)
    try:
        result = verify_postgres.main()
    finally:
        assert attempted == ["container", "volume"]
    assert result == (returncode or 1)
    stderr = capsys.readouterr().err
    assert "cleanup FAILED" in stderr
    assert "SYNTHETIC_PRIVATE" not in stderr
    if volume_fails:
        assert "volume" in stderr


def test_cleanup_does_not_replace_an_unhandled_verification_exception(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = mock_verification(monkeypatch, tmp_path)
    original = AssertionError("verification failed")
    run.side_effect = original
    monkeypatch.setattr(verify_postgres, "command", mock_docker_command)
    attempted: list[str] = []

    def cleanup(name: str, run_id: str, env: dict[str, str], *, volume: bool) -> None:
        attempted.append("volume" if volume else "container")
        raise RuntimeError("SYNTHETIC_PRIVATE_CLEANUP_DIAGNOSTIC")

    monkeypatch.setattr(verify_postgres, "cleanup_docker", cleanup)
    with pytest.raises(AssertionError) as error:
        verify_postgres.main()
    assert error.value is original
    assert attempted == ["container", "volume"]
    assert "SYNTHETIC_PRIVATE" not in capsys.readouterr().err


@pytest.mark.parametrize("pid_marker", [False, True])
def test_native_stop_failure_retains_data_and_fails_verification(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    pid_marker: bool,
) -> None:
    mock_verification(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["verify_postgres.py", "--native-bin", str(tmp_path / "bin")])
    owned_data: list[Path] = []

    def command(arguments: list[str], *, env: dict[str, str], timeout: int = 30) -> str:
        if "--version" in arguments:
            return "postgres (PostgreSQL) 17.11"
        if any("initdb" in argument for argument in arguments):
            data = Path(arguments[arguments.index("-D") + 1])
            data.mkdir()
            if pid_marker:
                (data / "postmaster.pid").write_text("test-owned process marker", encoding="utf-8")
            owned_data.append(data)
        if "stop" in arguments:
            raise subprocess.CalledProcessError(1, arguments, output="SYNTHETIC_PRIVATE")
        return ""

    monkeypatch.setattr(verify_postgres, "command", command)
    try:
        result = verify_postgres.main()
    finally:
        assert owned_data and owned_data[0].is_dir()
        assert (owned_data[0] / "postmaster.pid").is_file() is pid_marker
    assert result == 1
    stderr = capsys.readouterr().err
    assert "retained" in stderr
    assert "SYNTHETIC_PRIVATE" not in stderr


@pytest.mark.parametrize("volume", [False, True])
def test_cleanup_removes_only_exact_resource_with_matching_owner(
    monkeypatch: pytest.MonkeyPatch, volume: bool
) -> None:
    calls: list[list[str]] = []
    name = "fourgoats-pg03c-owned-test"

    def command(arguments: list[str], *, env: dict[str, str], timeout: int = 30) -> str:
        calls.append(arguments)
        if "inspect" in arguments:
            return "owned-test-run"
        if "rm" in arguments:
            assert arguments[-1] == name
            return name
        return "existing-production-resource\n" + name

    monkeypatch.setattr(verify_postgres, "command", command)
    verify_postgres.cleanup_docker(name, "owned-test-run", {}, volume=volume)
    assert sum("rm" in arguments for arguments in calls) == 1


@pytest.mark.parametrize("volume", [False, True])
def test_cleanup_refuses_foreign_owner(monkeypatch: pytest.MonkeyPatch, volume: bool) -> None:
    calls: list[list[str]] = []
    name = "fourgoats-pg03c-owned-test"

    def command(arguments: list[str], *, env: dict[str, str], timeout: int = 30) -> str:
        calls.append(arguments)
        return "another-run" if "inspect" in arguments else name

    monkeypatch.setattr(verify_postgres, "command", command)
    with pytest.raises(RuntimeError, match="not owned"):
        verify_postgres.cleanup_docker(name, "owned-test-run", {}, volume=volume)
    assert all("rm" not in arguments for arguments in calls)
