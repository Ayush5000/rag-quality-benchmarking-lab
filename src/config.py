"""Central configuration for the RAG Quality & Benchmarking Lab.

Saari settings .env se aati hain. Code mein kuch bhi hardcode nahi hota.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Tests mein in sab variables ko saaf karne ke liye list
ENV_VARS = (
    "OPENAI_API_KEY", "LLM_MODEL", "PRICE_INPUT_PER_1M", "PRICE_OUTPUT_PER_1M",
    "API_BUDGET_USD", "MAX_LLM_CALLS_PER_RUN", "ENABLE_AI_JUDGE", "ENABLE_CACHE",
    "EMBEDDING_MODEL", "CHUNK_SIZE", "CHUNK_OVERLAP", "TOP_K", "DATA_DIR", "LOG_LEVEL",
)


class ConfigError(ValueError):
    """Jab .env mein koi value galat ho."""


def _get_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _get_int(name: str, default: int, minimum: int | None = None) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name} ek whole number hona chahiye, mila: '{raw}'")
    if minimum is not None and value < minimum:
        raise ConfigError(f"{name} kam se kam {minimum} hona chahiye, mila: {value}")
    return value


def _get_float(name: str, default: float, minimum: float | None = None) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ConfigError(f"{name} ek number hona chahiye, mila: '{raw}'")
    if minimum is not None and value < minimum:
        raise ConfigError(f"{name} kam se kam {minimum} hona chahiye, mila: {value}")
    return value


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # OpenAI
    openai_api_key: str
    llm_model: str
    price_input_per_1m: float
    price_output_per_1m: float
    # Budget guard
    api_budget_usd: float
    max_llm_calls_per_run: int
    enable_ai_judge: bool
    enable_cache: bool
    # RAG defaults
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    top_k: int
    # Paths
    data_dir: Path
    upload_dir: Path
    chroma_dir: Path
    cache_dir: Path
    reports_dir: Path
    logs_dir: Path
    db_path: Path
    log_level: str

    @property
    def has_api_key(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def masked_api_key(self) -> str:
        """Key ka sirf chhota hissa dikhata hai, poori key kabhi nahi."""
        key = self.openai_api_key
        if not key:
            return "(not set)"
        if len(key) <= 8:
            return "****"
        return f"{key[:3]}...{key[-4:]}"

    def ensure_directories(self) -> None:
        for folder in (self.data_dir, self.upload_dir, self.chroma_dir,
                       self.cache_dir, self.reports_dir, self.logs_dir):
            folder.mkdir(parents=True, exist_ok=True)


def load_settings(env_file: str | Path | None = None) -> Settings:
    """.env padhkar Settings banata hai. Galat value par ConfigError deta hai."""
    env_path = Path(env_file) if env_file else PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)

    data_dir = Path(_get_str("DATA_DIR", "data"))
    if not data_dir.is_absolute():
        data_dir = PROJECT_ROOT / data_dir

    chunk_size = _get_int("CHUNK_SIZE", 500, minimum=50)
    chunk_overlap = _get_int("CHUNK_OVERLAP", 50, minimum=0)
    if chunk_overlap >= chunk_size:
        raise ConfigError(
            f"CHUNK_OVERLAP ({chunk_overlap}) CHUNK_SIZE ({chunk_size}) se chhota hona chahiye."
        )

    return Settings(
        openai_api_key=_get_str("OPENAI_API_KEY", ""),
        llm_model=_get_str("LLM_MODEL", "gpt-4o-mini"),
        price_input_per_1m=_get_float("PRICE_INPUT_PER_1M", 0.15, minimum=0.0),
        price_output_per_1m=_get_float("PRICE_OUTPUT_PER_1M", 0.60, minimum=0.0),
        api_budget_usd=_get_float("API_BUDGET_USD", 4.00, minimum=0.0),
        max_llm_calls_per_run=_get_int("MAX_LLM_CALLS_PER_RUN", 60, minimum=0),
        enable_ai_judge=_get_bool("ENABLE_AI_JUDGE", False),
        enable_cache=_get_bool("ENABLE_CACHE", True),
        embedding_model=_get_str("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        top_k=_get_int("TOP_K", 4, minimum=1),
        data_dir=data_dir,
        upload_dir=data_dir / "uploads",
        chroma_dir=data_dir / "chroma_db",
        cache_dir=data_dir / "cache",
        reports_dir=data_dir / "reports",
        logs_dir=data_dir / "logs",
        db_path=data_dir / "rag_lab.db",
        log_level=_get_str("LOG_LEVEL", "INFO").upper(),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """App ke liye cached settings (baar-baar .env nahi padhta)."""
    return load_settings()
