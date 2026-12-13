from contextlib import contextmanager
import os
import sqlite3
from pathlib import Path
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = Path(os.getenv('DATABASE_PATH', str(BASE_DIR / 'rag_lab.db'))).resolve()
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)


class Base(DeclarativeBase):
    pass


_engine_cache: dict[str, tuple] = {}


def get_database_url() -> str:
    explicit_url = os.getenv('DATABASE_URL', '').strip()
    if explicit_url:
        if explicit_url.startswith('postgres://'):
            return 'postgresql+psycopg2://' + explicit_url[len('postgres://'):]
        if explicit_url.startswith('postgresql://'):
            return 'postgresql+psycopg2://' + explicit_url[len('postgresql://'):]
        return explicit_url
    db_path = Path(DATABASE_PATH).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f'sqlite:///{db_path.as_posix()}'


def get_engine():
    url = get_database_url()
    cached = _engine_cache.get(url)
    if cached is not None:
        return cached[0]

    is_sqlite = url.startswith('sqlite')
    connect_args = {'check_same_thread': False, 'timeout': 20} if is_sqlite else {}
    engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)

    if is_sqlite:
        @event.listens_for(engine, 'connect')
        def _set_sqlite_pragmas(dbapi_conn, _record):
            cursor = dbapi_conn.cursor()
            cursor.execute('PRAGMA foreign_keys = ON')
            cursor.execute('PRAGMA busy_timeout = 20000')
            cursor.close()

    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _engine_cache[url] = (engine, session_factory)
    return engine


def get_session_factory():
    url = get_database_url()
    if url not in _engine_cache:
        get_engine()
    return _engine_cache[url][1]


@contextmanager
def session_scope() -> Session:
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db():
    factory = get_session_factory()
    db = factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def get_connection():
    """Backwards-compatible SQLite connection helper for raw SQL callers and legacy tests."""
    db_path = Path(DATABASE_PATH).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=20)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    connection.execute('PRAGMA busy_timeout = 20000')
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _ensure_column(conn, inspector, table: str, column: str, ddl_type: str):
    if table not in inspector.get_table_names():
        return
    existing = {col['name'] for col in inspector.get_columns(table)}
    if column not in existing:
        conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {column} {ddl_type}'))


def initialize_database():
    """Create missing tables and run safe additive column migrations without losing data."""
    import app.models  # noqa: F401 - ensures all ORM models register with Base.metadata

    engine = get_engine()
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        inspector = inspect(conn)
        _ensure_column(conn, inspector, 'users', 'username', 'VARCHAR(60)')
        _ensure_column(conn, inspector, 'users', 'full_name', 'VARCHAR(160)')
        if 'users' in inspector.get_table_names():
            conn.execute(
                text('CREATE UNIQUE INDEX IF NOT EXISTS uq_users_username_lower ON users (LOWER(username)) WHERE username IS NOT NULL')
            )
        _ensure_column(conn, inspector, 'documents', 'user_id', 'INTEGER REFERENCES users(id) ON DELETE CASCADE')
        _ensure_column(conn, inspector, 'documents', 'display_name', 'VARCHAR(255)')
        if 'documents' in inspector.get_table_names():
            conn.execute(text('UPDATE documents SET display_name = filename WHERE display_name IS NULL'))

        _ensure_column(conn, inspector, 'evaluation_runs', 'user_id', 'INTEGER REFERENCES users(id) ON DELETE CASCADE')
        _ensure_column(conn, inspector, 'evaluation_runs', 'rag_system_id', 'INTEGER')
        _ensure_column(conn, inspector, 'evaluation_runs', 'expected_answer', 'TEXT')
        _ensure_column(conn, inspector, 'evaluation_runs', 'reference_contexts_json', 'TEXT')

        _ensure_column(conn, inspector, 'rag_systems', 'retrieval_technique', "VARCHAR(64) DEFAULT 'tfidf_cosine'")
        _ensure_column(conn, inspector, 'chunks', 'page_number', 'INTEGER')

        bool_false = '0' if engine.dialect.name == 'sqlite' else 'FALSE'
        _ensure_column(conn, inspector, 'user_settings', 'smtp_enabled', f'BOOLEAN DEFAULT {bool_false}')
        _ensure_column(conn, inspector, 'user_settings', 'smtp_host', 'VARCHAR(255)')
        _ensure_column(conn, inspector, 'user_settings', 'smtp_port', 'INTEGER DEFAULT 587')
        _ensure_column(conn, inspector, 'user_settings', 'smtp_user', 'VARCHAR(254)')
        _ensure_column(conn, inspector, 'user_settings', 'smtp_password_enc', 'TEXT')
        _ensure_column(conn, inspector, 'user_settings', 'smtp_from', 'VARCHAR(254)')

        if 'rag_systems' in inspector.get_table_names():
            # Clean up removed sample/duplicate mock external bots while keeping historical benchmark snapshots intact.
            obsolete_filter = (
                "system_type = 'external_api' AND ("
                "endpoint_url LIKE '%/weak-bot/chat%' OR "
                "endpoint_url LIKE '%/v2/ask%' OR "
                "endpoint_url IN ('http://127.0.0.1:8001/chat', 'http://localhost:8001/chat', "
                "'http://127.0.0.1:8001/bm25/chat', 'http://localhost:8001/bm25/chat', "
                "'http://127.0.0.1:8001/hybrid/chat', 'http://localhost:8001/hybrid/chat', "
                "'http://127.0.0.1:8001/mmr/chat', 'http://localhost:8001/mmr/chat'))"
            )
            if 'benchmark_runs' in inspector.get_table_names():
                conn.execute(text(f"UPDATE benchmark_runs SET rag_system_id = NULL WHERE rag_system_id IN (SELECT id FROM rag_systems WHERE {obsolete_filter})"))
            if 'playground_sessions' in inspector.get_table_names():
                conn.execute(text(f"UPDATE playground_sessions SET rag_system_id = NULL WHERE rag_system_id IN (SELECT id FROM rag_systems WHERE {obsolete_filter})"))
            conn.execute(text(f"DELETE FROM rag_systems WHERE {obsolete_filter}"))
            conn.execute(
                text(
                    "UPDATE rag_systems SET name = 'Built-in Local RAG (TF-IDF Cosine)' "
                    "WHERE system_type = 'builtin_local' AND name = 'Built-in Local RAG (TF-IDF Extractive)'"
                )
            )
