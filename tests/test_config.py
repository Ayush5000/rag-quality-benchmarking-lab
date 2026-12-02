"""Config module ke tests."""
import pytest

from src.config import ENV_VARS, ConfigError, load_settings

NO_ENV_FILE = "this_file_does_not_exist.env"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    """Har test saaf environment se start kare, aur real data/ folder na chhuye."""
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


def test_defaults_load_correctly():
    s = load_settings(NO_ENV_FILE)
    assert s.llm_model == "gpt-4o-mini"
    assert s.chunk_size == 500
    assert s.chunk_overlap == 50
    assert s.top_k == 4
    assert s.api_budget_usd == 4.00
    assert s.enable_ai_judge is False
    assert s.has_api_key is False


def test_env_override(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "my-cheap-model")
    monkeypatch.setenv("TOP_K", "7")
    monkeypatch.setenv("ENABLE_AI_JUDGE", "true")
    s = load_settings(NO_ENV_FILE)
    assert s.llm_model == "my-cheap-model"
    assert s.top_k == 7
    assert s.enable_ai_judge is True


def test_invalid_number_raises(monkeypatch):
    monkeypatch.setenv("CHUNK_SIZE", "abc")
    with pytest.raises(ConfigError):
        load_settings(NO_ENV_FILE)


def test_negative_budget_raises(monkeypatch):
    monkeypatch.setenv("API_BUDGET_USD", "-1")
    with pytest.raises(ConfigError):
        load_settings(NO_ENV_FILE)


def test_overlap_must_be_smaller_than_chunk_size(monkeypatch):
    monkeypatch.setenv("CHUNK_SIZE", "100")
    monkeypatch.setenv("CHUNK_OVERLAP", "100")
    with pytest.raises(ConfigError):
        load_settings(NO_ENV_FILE)


def test_api_key_is_masked(monkeypatch):
    secret = "sk-test-1234567890abcdef"
    monkeypatch.setenv("OPENAI_API_KEY", secret)
    s = load_settings(NO_ENV_FILE)
    assert s.has_api_key is True
    assert secret not in s.masked_api_key
    assert s.masked_api_key.startswith("sk-")


def test_paths_are_inside_data_dir(tmp_path):
    s = load_settings(NO_ENV_FILE)
    assert s.upload_dir == tmp_path / "uploads"
    assert s.db_path == tmp_path / "rag_lab.db"
