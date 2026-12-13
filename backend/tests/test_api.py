import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from main import app
from app import database


def test_auth_documents_and_workspace_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'test.sqlite3')
    with TestClient(app) as client:
        first = client.post('/auth/register', json={'email':'first@example.com','password':'strong-password-123'})
        assert first.status_code == 201
        first_headers = {'Authorization': f"Bearer {first.json()['access_token']}"}
        upload = client.post('/documents/extract', headers=first_headers, files={'file':('policy.txt', b'Refunds are allowed within seven days.', 'text/plain')})
        assert upload.status_code == 200
        query = client.post('/rag/query', headers=first_headers, json={'query':'When are refunds allowed?'})
        assert query.status_code == 200
        assert 'seven days' in query.json()['answer']
        evaluation = client.post('/evaluate', headers=first_headers, json={'query':'refunds allowed','filename':'policy.txt','relevant_chunk_ids':[0]})
        assert evaluation.status_code == 200
        report_id = evaluation.json()['run_id']

        second = client.post('/auth/register', json={'email':'second@example.com','password':'another-password-456'})
        second_headers = {'Authorization': f"Bearer {second.json()['access_token']}"}
        assert client.get('/documents', headers=second_headers).json()['total_documents'] == 0
        assert client.get('/experiments', headers=second_headers).json()['total_runs'] == 0
        assert client.get(f'/reports/{report_id}', headers=second_headers).status_code == 404
        assert client.delete('/documents/1', headers=second_headers).status_code == 404
        assert client.get('/documents', headers=first_headers).json()['total_documents'] == 1
        # Same display filename is allowed in a different isolated workspace.
        duplicate_name = client.post('/documents/extract', headers=second_headers, files={'file':('policy.txt', b'Private workspace two content.', 'text/plain')})
        assert duplicate_name.status_code == 200
        assert client.get('/documents', headers=second_headers).json()['total_documents'] == 1


def test_api_requires_authentication(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'auth.sqlite3')
    with TestClient(app) as client:
        assert client.get('/documents').status_code == 401
        assert client.get('/dashboard').status_code == 401
        assert client.get('/rag-systems').status_code == 401
        assert client.get('/datasets').status_code == 401
        assert client.get('/benchmarks').status_code == 401
        assert client.get('/failures').status_code == 401


def test_settings_encryption_and_mock_rag_api(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'settings.sqlite3')
    with TestClient(app) as client:
        reg = client.post('/auth/register', json={'email': 'cfg@example.com', 'password': 'strong-password-123'})
        headers = {'Authorization': f"Bearer {reg.json()['access_token']}"}
        upd = client.put(
            '/settings',
            headers=headers,
            json={
                'full_name': 'Lab Engineer',
                'llm_judge_enabled': True,
                'llm_judge_base_url': 'https://api.openai.com/v1',
                'llm_judge_model': 'gpt-4o-mini',
                'llm_judge_api_key': 'sk-test-secret-key-8888',
                'correctness_threshold': 0.65,
                'smtp_enabled': True,
                'smtp_host': 'smtp.example.com',
                'smtp_port': 587,
                'smtp_user': 'alerts@example.com',
                'smtp_password': 'app-password-7777',
            },
        )
        assert upd.status_code == 200
        body = upd.json()
        assert body['has_llm_judge_api_key'] is True
        assert 'sk-test-secret-key-8888' not in str(body)
        assert body['masked_llm_judge_api_key'].endswith('8888')
        assert body['has_smtp_password'] is True
        assert 'app-password-7777' not in str(body)
        assert body['masked_smtp_password'].endswith('7777')

        db_sum = client.get('/database/summary', headers=headers)
        assert db_sum.status_code == 200
        assert db_sum.json()['engine'] == 'SQLite'
        assert any(t['table'] == 'dataset_questions' for t in db_sum.json()['tables'])

    # Verify bundled sample mock RAG API endpoints across full ShopEase KB
    import mock_rag_api

    with TestClient(mock_rag_api.app) as mock_client:
        r1 = mock_client.post('/chat', json={'query': 'How many days for a refund?'})
        assert r1.status_code == 200
        assert '7 days' in r1.json()['answer']
        assert len(r1.json()['contexts']) >= 1

        r_ship = mock_client.post('/chat', json={'query': 'What is the maximum order limit for Cash on Delivery?'})
        assert r_ship.status_code == 200
        assert '$200' in r_ship.json()['answer']

        r_greet = mock_client.post('/chat', json={'query': 'hi'})
        assert r_greet.status_code == 200
        assert 'ShopEase' in r_greet.json()['answer']

        r_openai = mock_client.post('/openai-rag/chat', json={'query': 'How long is the warranty on electronics?'})
        assert r_openai.status_code == 401


def test_unique_username_session_epoch_and_security_headers(tmp_path, monkeypatch):
    from app.services import security

    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'usernames.sqlite3')
    with TestClient(app) as client:
        r1 = client.post(
            '/auth/register',
            json={'username': 'ayush_rag', 'email': 'ayush1@example.com', 'password': 'strong-password-123'},
        )
        assert r1.status_code == 201
        assert r1.json()['user']['username'] == 'ayush_rag'
        assert 'no-store' in r1.headers.get('cache-control', '')
        assert r1.headers.get('x-content-type-options') == 'nosniff'
        assert r1.headers.get('x-frame-options') == 'DENY'
        token = r1.json()['access_token']

        # Case-insensitive duplicate username must be rejected with clear error
        r_dup = client.post(
            '/auth/register',
            json={'username': 'AYUSH_RAG', 'email': 'ayush2@example.com', 'password': 'strong-password-123'},
        )
        assert r_dup.status_code == 409
        assert 'Username already exists' in r_dup.json()['detail']

        # Can sign in using username as well as email
        r_login_uname = client.post(
            '/auth/login',
            json={'email': 'ayush_rag', 'password': 'strong-password-123'},
        )
        assert r_login_uname.status_code == 200
        assert r_login_uname.json()['user']['username'] == 'ayush_rag'

        # Existing token works while server epoch matches
        assert client.get('/auth/me', headers={'Authorization': f'Bearer {token}'}).status_code == 200

        # Simulating backend restart rotates SERVER_SESSION_EPOCH -> requires re-login
        monkeypatch.setattr(security, 'SERVER_SESSION_EPOCH', 'restarted-epoch-xyz')
        assert client.get('/auth/me', headers={'Authorization': f'Bearer {token}'}).status_code == 401


def test_render_postgres_url_and_origin_normalization(monkeypatch):
    from app import config

    monkeypatch.setenv('DATABASE_URL', 'postgres://u:p@dpg-xyz.oregon-postgres.render.com/raglab')
    assert database.get_database_url() == 'postgresql+psycopg2://u:p@dpg-xyz.oregon-postgres.render.com/raglab'
    monkeypatch.setenv('DATABASE_URL', 'postgresql://u:p@host/db')
    assert database.get_database_url() == 'postgresql+psycopg2://u:p@host/db'
    assert config._normalize_origin('raglab-frontend.onrender.com/') == 'https://raglab-frontend.onrender.com'
    assert config._normalize_origin('http://localhost:5173') == 'http://localhost:5173'


def test_unified_web_service_serves_health_and_api_404_boundaries(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'spa_web.sqlite3')
    with TestClient(app) as client:
        assert client.get('/health').json() == {'status': 'healthy'}
        assert client.get('/api/status').json()['status'] == 'success'
        # API paths must never be swallowed by SPA fallback
        assert client.get('/benchmarks/999999').status_code == 401
        assert client.get('/api/nonexistent').status_code == 404
