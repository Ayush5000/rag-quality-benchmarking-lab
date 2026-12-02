"""System health checks for the Home page."""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path

from src.config import Settings
from src.database.db import get_schema_version, init_db

REQUIRED_PACKAGES = ("streamlit", "pandas", "plotly", "dotenv", "pytest")


@dataclass
class HealthCheck:
    name: str
    status: str  # "ok" | "warn" | "error"
    detail: str


def _check_python() -> HealthCheck:
    v = sys.version_info
    version = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) >= (3, 10):
        return HealthCheck("Python version", "ok", version)
    return HealthCheck("Python version", "error", f"{version}: Python 3.10+ chahiye")


def _check_packages() -> list[HealthCheck]:
    results = []
    for pkg in REQUIRED_PACKAGES:
        found = importlib.util.find_spec(pkg) is not None
        results.append(
            HealthCheck(f"Package: {pkg}", "ok" if found else "error",
                        "installed" if found else "missing, pip install -r requirements.txt")
        )
    return results


def _check_writable(folder: Path) -> HealthCheck:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return HealthCheck(f"Folder: {folder.name}/", "ok", "writable")
    except OSError as exc:
        return HealthCheck(f"Folder: {folder.name}/", "error", f"write nahi ho pa raha: {exc}")


def _check_database(settings: Settings) -> HealthCheck:
    try:
        init_db(settings.db_path)
        version = get_schema_version(settings.db_path)
        return HealthCheck("SQLite database", "ok", f"{settings.db_path.name} (schema v{version})")
    except Exception as exc:  # noqa: BLE001
        return HealthCheck("SQLite database", "error", str(exc))


def _check_api_key(settings: Settings) -> HealthCheck:
    if settings.has_api_key:
        return HealthCheck("OpenAI API key", "ok", f"loaded ({settings.masked_api_key})")
    return HealthCheck(
        "OpenAI API key", "warn",
        "set nahi hai: Phase 1 mein zaroorat nahi, Phase 3 se pehle .env mein dalna"
    )


def _check_budget(settings: Settings) -> HealthCheck:
    if settings.api_budget_usd <= 0:
        return HealthCheck("API budget limit", "warn", "budget 0 hai: koi LLM call allowed nahi hogi")
    return HealthCheck(
        "API budget limit", "ok",
        f"${settings.api_budget_usd:.2f} max, {settings.max_llm_calls_per_run} calls/run"
    )


def run_health_checks(settings: Settings) -> list[HealthCheck]:
    checks: list[HealthCheck] = [_check_python()]
    checks.extend(_check_packages())
    for folder in (settings.upload_dir, settings.chroma_dir, settings.cache_dir,
                   settings.reports_dir, settings.logs_dir):
        checks.append(_check_writable(folder))
    checks.append(_check_database(settings))
    checks.append(_check_api_key(settings))
    checks.append(_check_budget(settings))
    return checks
