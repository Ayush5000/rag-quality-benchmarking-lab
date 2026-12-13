import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from fastapi.testclient import TestClient

from main import app
from app import database
from app.services import security


def test_end_to_end_external_rag_playground_benchmark_comparison_and_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'e2e.sqlite3')
    monkeypatch.setattr(
        security.socket,
        'getaddrinfo',
        lambda host, port, type=None: [(2, 1, 6, '', ('93.184.216.34', 443))],
    )

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == '/good/chat':
            body = json.loads(request.content.decode())
            q = body.get('query', '')
            if 'timeout' in q.lower():
                raise httpx.ReadTimeout('simulated timeout', request=request)
            if 'gift' in q.lower():
                return httpx.Response(
                    200,
                    json={
                        'answer': 'Gift cards are non-refundable.',
                        'contexts': ['Gift cards are non-refundable. Products damaged due to customer misuse are not eligible.'],
                        'sources': ['refund_policy.pdf'],
                        'session_id': body.get('session_id') or 'sess-good-1',
                        'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'total_tokens': 120},
                    },
                )
            return httpx.Response(
                200,
                json={
                    'answer': 'Customers can request a refund within 7 days of delivery.',
                    'contexts': ['Customers can request a refund within 7 days of delivery. Products must be unused.'],
                    'sources': ['refund_policy.pdf'],
                    'session_id': body.get('session_id') or 'sess-good-1',
                    'usage': {'prompt_tokens': 100, 'completion_tokens': 30, 'total_tokens': 130},
                },
            )
        if path == '/nested/ask':
            body = json.loads(request.content.decode())
            assert 'prompt' in body
            return httpx.Response(
                200,
                json={
                    'data': {
                        'reply': 'Customers get 90 days for cash refunds without packaging.',
                        # Intentionally omits contexts to verify graceful unavailable handling
                    },
                    'meta': {'conversation_id': 'nested-99'},
                },
            )
        return httpx.Response(404, json={'detail': 'not found'})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr('app.services.external_connector.httpx.Client', lambda *a, **kw: real_client(transport=transport))

    with TestClient(app) as client:
        # 1. Register user A
        reg_a = client.post('/auth/register', json={'email': 'bench@example.com', 'password': 'strong-password-123'})
        assert reg_a.status_code == 201
        headers_a = {'Authorization': f"Bearer {reg_a.json()['access_token']}"}

        # 2. Connect two external RAG systems with different JSON schemas
        sys1_res = client.post(
            '/rag-systems',
            headers=headers_a,
            json={
                'name': 'Good RAG Bot',
                'system_type': 'external_api',
                'endpoint_url': 'https://good.example.com/good/chat',
                'auth_type': 'bearer',
                'api_key': 'tok-good-1234',
                'request_template': {'query': '{{query}}', 'session_id': '{{session_id}}'},
                'answer_field': 'answer',
                'contexts_field': 'contexts',
                'sources_field': 'sources',
                'session_id_field': 'session_id',
                'token_usage_field': 'usage',
                'input_cost_per_1k': 0.001,
                'output_cost_per_1k': 0.002,
            },
        )
        assert sys1_res.status_code == 201
        sys1_id = sys1_res.json()['system']['id']

        sys2_res = client.post(
            '/rag-systems',
            headers=headers_a,
            json={
                'name': 'Nested Weak Bot (No Contexts)',
                'system_type': 'external_api',
                'endpoint_url': 'https://nested.example.com/nested/ask',
                'auth_type': 'none',
                'request_template': {'prompt': '{{query}}'},
                'answer_field': 'data.reply',
                'contexts_field': '',
                'sources_field': '',
                'session_id_field': 'meta.conversation_id',
            },
        )
        assert sys2_res.status_code == 201
        sys2_id = sys2_res.json()['system']['id']

        # 3. Test connection
        test1 = client.post(f'/rag-systems/{sys1_id}/test', headers=headers_a)
        assert test1.status_code == 200
        assert test1.json()['ok'] is True
        assert '7 days' in test1.json()['extracted_answer']

        # 4. Playground conversation + timeout error
        pg1 = client.post(
            '/playground/query',
            headers=headers_a,
            json={'rag_system_id': sys1_id, 'query': 'What is the refund window?'},
        )
        assert pg1.status_code == 200
        assert pg1.json()['success'] is True
        sess_id = pg1.json()['session']['id']

        pg_err = client.post(
            '/playground/query',
            headers=headers_a,
            json={'rag_system_id': sys1_id, 'session_id': sess_id, 'query': 'Simulate timeout please'},
        )
        assert pg_err.status_code == 200
        assert pg_err.json()['success'] is False
        assert pg_err.json()['error_type'] == 'timeout'

        # 5. Import JSON dataset
        ds_payload = json.dumps({
            'questions': [
                {
                    'question': 'How many days do customers have to request a refund?',
                    'expected_answer': 'Customers can request a refund within 7 days of delivery.',
                    'reference_contexts': ['Customers can request a refund within 7 days of delivery.'],
                    'relevant_doc_ids': ['refund_policy.pdf'],
                },
                {
                    'question': 'Are gift cards eligible for a refund?',
                    'expected_answer': 'Gift cards are non-refundable.',
                    'reference_contexts': ['Gift cards are non-refundable.'],
                    'relevant_doc_ids': ['refund_policy.pdf'],
                },
            ]
        }).encode('utf-8')
        imp = client.post(
            '/datasets/import',
            headers=headers_a,
            data={'name': 'ShopEase Core QA'},
            files={'file': ('shopease.json', ds_payload, 'application/json')},
        )
        assert imp.status_code == 201
        ds_id = imp.json()['dataset']['id']
        assert imp.json()['imported_count'] == 2

        # 6. Run head-to-head comparison across both systems
        cmp_res = client.post(
            '/benchmarks/compare',
            headers=headers_a,
            json={'rag_system_ids': [sys1_id, sys2_id], 'dataset_id': ds_id},
        )
        assert cmp_res.status_code == 201
        runs = cmp_res.json()['runs']
        assert len(runs) == 2
        good_run, weak_run = runs[0], runs[1]

        assert good_run['summary_metrics']['avg_correctness'] > weak_run['summary_metrics']['avg_correctness']
        assert good_run['summary_metrics']['avg_precision_at_k'] == 1.0
        assert good_run['summary_metrics']['total_estimated_cost_usd'] > 0
        # Nested bot returned no contexts -> retrieval & faithfulness must be None (unavailable), NOT fabricated
        assert weak_run['summary_metrics']['avg_precision_at_k'] is None
        assert weak_run['summary_metrics']['avg_faithfulness'] is None

        # 7. Failure analysis records exist for weak run
        fails = client.get(f"/failures?benchmark_run_id={weak_run['id']}", headers=headers_a)
        assert fails.status_code == 200
        assert fails.json()['total_failures'] > 0

        # 8. Export CSV, JSON, PDF reports
        csv_rep = client.get(f"/reports/benchmark/{good_run['id']}/csv", headers=headers_a)
        assert csv_rep.status_code == 200
        assert 'answer_correctness' in csv_rep.text

        json_rep = client.get(f"/reports/benchmark/{good_run['id']}/json", headers=headers_a)
        assert json_rep.status_code == 200
        assert json_rep.json()['benchmark_run']['id'] == good_run['id']

        pdf_rep = client.get(f"/reports/benchmark/{good_run['id']}/pdf", headers=headers_a)
        assert pdf_rep.status_code == 200
        assert pdf_rep.content.startswith(b'%PDF-')

        # 9. Dashboard reflects actual counts
        dash = client.get('/dashboard', headers=headers_a).json()
        assert dash['total_benchmark_runs'] == 2
        assert dash['total_questions_tested'] == 4

        # 10. Sample dataset & sample documents loaders work per user
        sample_ds = client.post('/datasets/load-sample', headers=headers_a)
        assert sample_ds.status_code == 201
        assert sample_ds.json()['imported_count'] == 10

        sample_docs = client.post('/documents/load-samples', headers=headers_a)
        assert sample_docs.status_code == 201
        assert sample_docs.json()['loaded_count'] >= 5

        # 11. User B isolation check
        reg_b = client.post('/auth/register', json={'email': 'other@example.com', 'password': 'strong-password-456'})
        headers_b = {'Authorization': f"Bearer {reg_b.json()['access_token']}"}
        assert client.get(f'/datasets/{ds_id}', headers=headers_b).status_code == 404
        assert client.get(f"/benchmarks/{good_run['id']}", headers=headers_b).status_code == 404
        assert client.get(f"/reports/benchmark/{good_run['id']}/pdf", headers=headers_b).status_code == 404
        assert client.get('/failures', headers=headers_b).json()['total_failures'] == 0
