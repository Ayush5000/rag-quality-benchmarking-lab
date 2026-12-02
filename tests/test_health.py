"""Health check ke tests."""
import pytest

from src.config import ENV_VARS, load_settings
from src.health import run_health_checks


@pytest.fixture
def settings(monkeypatch, tmp_path):
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return load_settings("this_file_does_not_exist.env")


def test_no_errors_in_fresh_setup(settings):
    checks = run_health_checks(settings)
    errors = [c for c in checks if c.status == "error"]
    assert errors == [], f"Unexpected errors: {errors}"


def test_missing_api_key_is_warning_not_error(settings):
    checks = run_health_checks(settings)
    api = next(c for c in checks if c.name == "OpenAI API key")
    assert api.status == "warn"


def test_api_key_present_is_ok_and_hidden(monkeypatch, tmp_path):
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-abcdefghijkl")
    s = load_settings("this_file_does_not_exist.env")
    api = next(c for c in run_health_checks(s) if c.name == "OpenAI API key")
    assert api.status == "ok"
    assert "sk-secret-abcdefghijkl" not in api.detail


def test_database_check_creates_db(settings):
    run_health_checks(settings)
    assert settings.db_path.exists()
