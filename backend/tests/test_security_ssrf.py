import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json
import httpx
import pytest
from fastapi.testclient import TestClient

from main import app
from app import database
from app.services import security


@pytest.mark.parametrize(
    'bad_url',
    [
        'http://127.0.0.1:8001/chat',
        'http://localhost:8001/chat',
        'http://[::1]:8001/chat',
        'http://169.254.169.254/latest/meta-data/',
        'http://metadata.google.internal/computeMetadata/v1/',
        'http://10.0.0.5/internal',
        'http://172.16.10.4/rag',
        'http://192.168.1.25/rag',
        'http://0.0.0.0:8000/chat',
        'http://service.internal/rag',
        'ftp://example.com/file',
        'https://user:pass@example.com/rag',
    ],
)
def test_ssrf_blocks_unsafe_destinations_by_default(bad_url):
    with pytest.raises(security.SSRFBlockedError):
        security.validate_external_url(bad_url, allow_local_override=False)


def test_ssrf_blocks_dns_resolving_to_private_ip(monkeypatch):
    def fake_getaddrinfo(host, port, type=None):
        return [(2, 1, 6, '', ('10.20.30.40', 443))]

    monkeypatch.setattr(security.socket, 'getaddrinfo', fake_getaddrinfo)
    with pytest.raises(security.SSRFBlockedError, match='blocked private'):
        security.validate_external_url('https://rebind.example.com/rag', allow_local_override=False)


def test_ssrf_blocks_redirects_on_external_invocation(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'ssrf_redir.sqlite3')
    monkeypatch.setattr(
        security.socket,
        'getaddrinfo',
        lambda host, port, type=None: [(2, 1, 6, '', ('93.184.216.34', 443))],
    )

    transport = httpx.MockTransport(
        lambda request: httpx.Response(302, headers={'Location': 'http://169.254.169.254/latest/meta-data/'})
    )
    real_client = httpx.Client

    def mock_client_factory(*args, **kwargs):
        return real_client(transport=transport)

    monkeypatch.setattr('app.services.external_connector.httpx.Client', mock_client_factory)

    with TestClient(app) as client:
        reg = client.post('/auth/register', json={'email': 'sec@example.com', 'password': 'strong-password-123'})
        headers = {'Authorization': f"Bearer {reg.json()['access_token']}"}
        created = client.post(
            '/rag-systems',
            headers=headers,
            json={
                'name': 'Redirecting Bot',
                'system_type': 'external_api',
                'endpoint_url': 'https://rag.example.com/chat',
                'auth_type': 'bearer',
                'api_key': 'super-secret-token-9999',
            },
        )
        assert created.status_code == 201
        sys_data = created.json()['system']
        # Credential must be masked and never returned in plaintext
        assert 'super-secret-token-9999' not in json.dumps(sys_data)
        assert sys_data['has_credentials'] is True
        assert sys_data['masked_credential'].endswith('9999')

        test_res = client.post(f"/rag-systems/{sys_data['id']}/test", headers=headers)
        assert test_res.status_code == 200
        body = test_res.json()
        assert body['ok'] is False
        assert body['error_type'] == 'ssrf_redirect_blocked'
