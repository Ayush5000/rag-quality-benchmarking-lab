"""Database helper ke tests."""
import pytest

from src.database.db import SCHEMA_VERSION, get_connection, get_schema_version, init_db


def test_init_db_creates_file_and_schema_version(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    assert db.exists()
    assert get_schema_version(db) == SCHEMA_VERSION


def test_init_db_is_idempotent(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    init_db(db)  # dobara chalane par error nahi aana chahiye
    assert get_schema_version(db) == SCHEMA_VERSION


def test_connection_rolls_back_on_error(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    with pytest.raises(RuntimeError):
        with get_connection(db) as conn:
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('temp', '1')")
            raise RuntimeError("boom")
    with get_connection(db) as conn:
        row = conn.execute("SELECT * FROM app_meta WHERE key = 'temp'").fetchone()
    assert row is None  # rollback ho gaya
