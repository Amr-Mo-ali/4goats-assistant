"""A failed fresh core build must never fall through to an existing runtime tag."""

import json
import subprocess
from pathlib import Path

from scripts import verify_containers


def test_failed_core_build_stops_before_any_runtime_container(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[1] / "containers/intake-operator.example.json"
    (tmp_path / "containers").mkdir()
    (tmp_path / "containers/intake-operator.example.json").write_bytes(source.read_bytes())
    monkeypatch.setattr(verify_containers, "ROOT", tmp_path)
    monkeypatch.setattr(
        verify_containers, "verify_local_context", lambda *args: ["docker", "--context", "local"]
    )
    monkeypatch.setattr(verify_containers.subprocess, "check_output", lambda *args, **kwargs: "")
    commands = []

    def command(arguments, **kwargs):
        commands.append(arguments)
        return subprocess.CompletedProcess(arguments, 1 if "build" in arguments else 0)

    monkeypatch.setattr(verify_containers.subprocess, "run", command)
    monkeypatch.setattr("sys.argv", ["verify_containers.py", "--bundle", str(tmp_path)])
    assert verify_containers.main() == 1
    builds = [arguments for arguments in commands if "build" in arguments]
    assert len(builds) == 1 and builds[0][-2:] == ["build", "intake"]
    assert all("run" not in arguments and "up" not in arguments for arguments in commands)
    result = next((tmp_path / ".cache/containerization").glob("*/result.json"))
    assert json.loads(result.read_bytes())["resources_cleaned"]
