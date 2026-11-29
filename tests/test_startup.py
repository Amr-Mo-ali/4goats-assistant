import pytest
from fastapi.testclient import TestClient

from fourgoats_assistant.bootstrap.settings import Environment, Settings
from fourgoats_assistant.entrypoints.http import create_app


@pytest.mark.http
def test_liveness_has_a_small_public_contract() -> None:
    with TestClient(create_app(Settings(environment=Environment.TEST))) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("value", ["", "prod", "PRODUCTION", "secret-value"])
def test_invalid_environment_fails_without_echoing_input(value: str) -> None:
    with pytest.raises(ValueError) as error:
        Settings.from_env({"FOURGOATS_ENVIRONMENT": value})
    assert str(error.value) == "FOURGOATS_ENVIRONMENT must be local, test, or production"


def test_missing_environment_defaults_to_local() -> None:
    assert Settings.from_env({}).environment is Environment.LOCAL


def test_startup_reads_environment_and_rejects_bad_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FOURGOATS_ENVIRONMENT", "unknown")
    with pytest.raises(ValueError, match="FOURGOATS_ENVIRONMENT"):
        create_app()


@pytest.mark.http
def test_separate_app_instances_do_not_share_documentation_configuration() -> None:
    local_app = create_app(Settings(environment=Environment.LOCAL))
    production_app = create_app(Settings(environment=Environment.PRODUCTION))
    with TestClient(local_app) as local, TestClient(production_app) as production:
        assert local.get("/docs").status_code == 200
        assert local.get("/openapi.json").status_code == 200
        assert production.get("/docs").status_code == 404
        assert production.get("/openapi.json").status_code == 404
        assert production.get("/health/live").status_code == 200
