import sys
from pathlib import Path
from fastapi.testclient import TestClient
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'shopease-rag-chatbot' / 'backend'))

from app.services.document_processor import extract_text
from app.services.report_generator import build_benchmark_report_payload, generate_benchmark_csv, generate_benchmark_pdf
import chatbot_server


def test_55_page_handbook_pdf_is_valid_and_extractable():
    pdf_path = ROOT / 'docs' / 'sample_policies' / 'ShopEase_Store_Policy_Handbook_55_Pages.pdf'
    assert pdf_path.exists()
    reader = PdfReader(str(pdf_path))
    assert 50 <= len(reader.pages) <= 60
    text = extract_text(pdf_path.read_bytes(), pdf_path.name)
    assert 'Cash on Delivery (COD) is available only for domestic orders up to $200' in text
    assert '1-year manufacturer warranty' in text


def test_multiple_similarity_techniques_over_same_55_page_handbook():
    with TestClient(chatbot_server.app) as client:
        catalog = client.get('/chatbots')
        assert catalog.status_code == 200
        body = catalog.json()
        assert body['handbook_pages'] >= 50
        assert body['indexed_chunks'] == 28
        assert len(body['chatbots']) >= 5

        for endpoint, expected_tech in [
            ('/chat', 'tfidf_cosine'),
            ('/bm25/chat', 'bm25_okapi'),
            ('/hybrid/chat', 'hybrid_rerank'),
            ('/mmr/chat', 'mmr_diverse'),
        ]:
            resp = client.post(endpoint, json={'query': 'What is the maximum order limit for Cash on Delivery?', 'top_k': 3})
            assert resp.status_code == 200
            data = resp.json()
            assert data['technique'] == expected_tech
            assert '$200' in data['answer']
            assert len(data['contexts']) >= 1
            assert data['ranked_chunks'][0]['doc_id'] == 'ShopEase_Store_Policy_Handbook_55_Pages.pdf'


def test_csv_and_pdf_reports_have_non_empty_na_and_recommendations():
    from types import SimpleNamespace
    from datetime import datetime, timezone

    run = SimpleNamespace(
        id=99,
        status='completed',
        system_name_snapshot='Built-in Local RAG',
        dataset_name_snapshot='ShopEase',
        total_questions=1,
        completed_questions=1,
        failed_questions=1,
        llm_judge_used=False,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        summary_metrics_json='{"avg_correctness": 0.1, "avg_latency_ms": 1.0, "success_rate": 1.0}',
        methodology_json='{}',
    )
    res_row = SimpleNamespace(
        id=1,
        question='What is refund period?',
        expected_answer='7 days.',
        actual_answer='I could not find relevant information.',
        retrieved_contexts_json='[]',
        citations_json='[]',
        reference_contexts_json='[]',
        latency_ms=1.0,
        http_status=200,
        success=True,
        error_type=None,
        error_message=None,
        token_usage_json=None,
        estimated_cost_usd=None,
        metrics_json='{"answer_correctness": 0.1, "retrieval": {"available": false}, "faithfulness": {"available": false}}',
        failure_reasons_json='[{"category": "incorrect_answer", "reason": "Low correctness"}]',
    )
    payload = build_benchmark_report_payload(run, [res_row])
    csv_out = generate_benchmark_csv(payload)
    assert 'N/A (no retrieved contexts)' in csv_out
    assert 'improvement_recommendations' in csv_out
    pdf_out = generate_benchmark_pdf(payload)
    assert pdf_out.startswith(b'%PDF-')
    assert len(pdf_out) > 2000


def test_builtin_similarity_techniques_registered_and_benchmarked_in_raglab(tmp_path, monkeypatch):
    from main import app
    from app import database

    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'techniques_raglab.sqlite3')
    policy_text = (
        'Section 1 Refunds: Customers may return eligible unused products within 7 days of delivery for a full refund.\n\n'
        'Section 2 Cash on Delivery: Cash on Delivery (COD) is available only for domestic orders up to $200 with a $3 fee.\n\n'
        'Section 3 Warranty: ShopEase Electronics carry a 1-year manufacturer warranty covering factory defects.'
    )

    with TestClient(app) as client:
        reg = client.post(
            '/auth/register',
            json={'email': 'techuser@example.com', 'password': 'strong-password-123', 'full_name': 'Tech Tester'},
        )
        assert reg.status_code == 201
        headers = {'Authorization': f"Bearer {reg.json()['access_token']}"}

        systems_resp = client.get('/rag-systems', headers=headers)
        assert systems_resp.status_code == 200
        systems = systems_resp.json()['systems']
        builtins = [s for s in systems if s['system_type'] == 'builtin_local']
        techniques = {s['retrieval_technique']: s for s in builtins}
        assert {'tfidf_cosine', 'bm25_okapi', 'hybrid_rerank', 'mmr_diverse'} <= set(techniques.keys())

        # Built-in similarity bots are protected from deletion
        assert client.delete(f"/rag-systems/{techniques['bm25_okapi']['id']}", headers=headers).status_code == 400

        upload = client.post(
            '/documents/extract',
            headers=headers,
            files={'file': ('shopease_test_policy.txt', policy_text.encode('utf-8'), 'text/plain')},
        )
        assert upload.status_code == 200

        # Typo-tolerant Hybrid bot should still match Cash on Delivery despite typo "Delivry"
        pg_hybrid = client.post(
            '/playground/query',
            headers=headers,
            json={
                'rag_system_id': techniques['hybrid_rerank']['id'],
                'query': 'Cash on Delivry limit',
                'top_k': 2,
            },
        )
        assert pg_hybrid.status_code == 200
        assert '$200' in pg_hybrid.json()['response_message']['content']

        # Test connection across all 4 built-in similarity bots
        for tech, sys_item in techniques.items():
            test_resp = client.post(f"/rag-systems/{sys_item['id']}/test", headers=headers)
            assert test_resp.status_code == 200, f'{tech} failed'
            assert test_resp.json()['ok'] is True
            assert '7 days' in test_resp.json()['extracted_answer']

        # Create dataset via JSON import and compare all 4 built-in similarity bots in one run
        import json as _json
        ds_bytes = _json.dumps({
            'questions': [
                {
                    'question': 'What is the refund window for unused products?',
                    'expected_answer': 'Customers may return eligible unused products within 7 days of delivery.',
                    'reference_contexts': ['Customers may return eligible unused products within 7 days of delivery for a full refund.'],
                },
                {
                    'question': 'What is the maximum order limit for Cash on Delivery?',
                    'expected_answer': 'Cash on Delivery is available up to $200.',
                    'reference_contexts': ['Cash on Delivery (COD) is available only for domestic orders up to $200 with a $3 fee.'],
                },
            ]
        }).encode('utf-8')
        ds = client.post(
            '/datasets/import',
            headers=headers,
            data={'name': 'Similarity Tech Compare Set'},
            files={'file': ('compare.json', ds_bytes, 'application/json')},
        )
        assert ds.status_code == 201
        ds_id = ds.json()['dataset']['id']

        cmp_resp = client.post(
            '/benchmarks/compare',
            headers=headers,
            json={
                'dataset_id': ds_id,
                'rag_system_ids': [s['id'] for s in builtins],
                'top_k': 2,
            },
        )
        assert cmp_resp.status_code == 201
        runs = cmp_resp.json()['runs']
        assert len(runs) == 4
        for r in runs:
            assert r['status'] == 'completed'
            assert r['summary_metrics']['avg_correctness'] > 0.4


def test_pdf_exact_page_verification_proof_in_playground_and_benchmarks(tmp_path, monkeypatch):
    import json as _json
    from main import app
    from app import database

    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'pdf_page_proof.sqlite3')
    pdf_path = ROOT / 'docs' / 'sample_policies' / 'ShopEase_Store_Policy_Handbook_55_Pages.pdf'
    reader = PdfReader(str(pdf_path))
    expected_cod_pages = {
        idx
        for idx, page in enumerate(reader.pages, start=1)
        if 'up to $200' in (page.extract_text() or '')
    }
    assert expected_cod_pages

    with TestClient(app) as client:
        reg = client.post(
            '/auth/register',
            json={'username': 'page_verifier', 'email': 'pageverify@example.com', 'password': 'strong-password-123'},
        )
        assert reg.status_code == 201
        headers = {'Authorization': f"Bearer {reg.json()['access_token']}"}

        up = client.post(
            '/documents/extract',
            headers=headers,
            files={'file': (pdf_path.name, pdf_path.read_bytes(), 'application/pdf')},
        )
        assert up.status_code == 200
        doc_id = up.json()['id']
        chunks_resp = client.get(f'/documents/{doc_id}/chunks', headers=headers)
        assert chunks_resp.status_code == 200
        assert any(c.get('page_number') in expected_cod_pages for c in chunks_resp.json()['chunks'])

        pg = client.post(
            '/playground/query',
            headers=headers,
            json={'query': 'What is the maximum order limit for Cash on Delivery?', 'top_k': 2},
        )
        assert pg.status_code == 200
        resp_msg = pg.json()['response_message']
        assert '$200' in resp_msg['content']
        returned_pages = {c['page_number'] for c in resp_msg['contexts'] if c.get('page_number')}
        assert returned_pages
        assert returned_pages & expected_cod_pages

        ds_bytes = _json.dumps({
            'questions': [
                {
                    'question': 'What is the maximum order limit for Cash on Delivery?',
                    'expected_answer': 'Cash on Delivery is available up to $200.',
                    'reference_contexts': ['Cash on Delivery (COD) is available only for domestic orders up to $200.'],
                }
            ]
        }).encode('utf-8')
        ds = client.post(
            '/datasets/import',
            headers=headers,
            data={'name': 'PDF Page Check'},
            files={'file': ('pdf_check.json', ds_bytes, 'application/json')},
        )
        assert ds.status_code == 201

        systems = client.get('/rag-systems', headers=headers).json()['systems']
        builtin_id = next(s['id'] for s in systems if s['system_type'] == 'builtin_local')
        run_resp = client.post(
            '/benchmarks/run',
            headers=headers,
            json={'rag_system_id': builtin_id, 'dataset_id': ds.json()['dataset']['id'], 'top_k': 2},
        )
        assert run_resp.status_code == 201
        run_id = run_resp.json()['run']['id']

        run_detail = client.get(f'/benchmarks/{run_id}', headers=headers).json()
        qres = run_detail['results'][0]
        sv = qres['metrics']['source_verification']
        assert sv['available'] is True
        assert set(sv['page_numbers']) & expected_cod_pages
        assert 'Doubt this result? Open' in sv['message']
        assert 'Page ' in sv['message']

        csv_resp = client.get(f'/reports/benchmark/{run_id}/csv', headers=headers)
        assert csv_resp.status_code == 200
        assert 'source_pages_and_verification' in csv_resp.text
        assert 'Doubt this result? Open' in csv_resp.text


def test_standalone_medical_and_banking_external_rag_not_preadded_and_supports_3_methods(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import httpx
    from main import app
    from app import database
    from app.services import external_connector, security

    sys.path.insert(0, str(ROOT / 'external_demo_apis'))
    import multi_domain_rag_api

    # 1. Confirm standalone medical/banking bots are NOT pre-seeded inside RAGLAB
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'external_unregistered.sqlite3')
    with TestClient(app) as client:
        reg = client.post(
            '/auth/register',
            json={'username': 'demo_tester', 'email': 'demotester@example.com', 'password': 'strong-password-123'},
        )
        assert reg.status_code == 201
        headers = {'Authorization': f"Bearer {reg.json()['access_token']}"}
        names = [s['name'].lower() for s in client.get('/rag-systems', headers=headers).json()['systems']]
        assert all('medical' not in n and 'careplus' not in n and 'banking' not in n and 'fintrust' not in n for n in names)

    # 2. Verify all 3 standalone API methods directly (POST X-API-Key, GET ?q=, POST Bearer nested JSON)
    with TestClient(multi_domain_rag_api.app) as api_client:
        assert api_client.post('/medical/ask', json={'query': 'fasting'}).status_code == 401
        m1 = api_client.post(
            '/medical/ask',
            headers={'X-API-Key': 'careplus-med-2026'},
            json={'query': 'How long do patients fast before blood glucose test?', 'top_k': 2},
        )
        assert m1.status_code == 200
        assert '10 to 12 hours' in m1.json()['answer']
        assert m1.json()['contexts'][0]['page_number'] == 7

        m2 = api_client.get('/medical/consult', params={'q': 'video tele-consultation cancellation refund'})
        assert m2.status_code == 200
        assert '4 hours' in m2.json()['reply']
        assert m2.json()['evidence'][0]['page_number'] == 4

        assert api_client.post('/banking/chat', json={'prompt': 'loan credit score'}).status_code == 401
        m3 = api_client.post(
            '/banking/chat',
            headers={'Authorization': 'Bearer fintrust-bank-2026'},
            json={'prompt': 'What credit score is required for a Personal Loan?'},
        )
        assert m3.status_code == 200
        assert '720' in m3.json()['result']['message']
        assert 'FinTrust_Loan_Underwriting_Manual.pdf (p.8)' in m3.json()['meta']['refs']

    # 3. Verify RAGLAB's external connector invokes all 3 contracts accurately
    monkeypatch.setattr(
        security.socket,
        'getaddrinfo',
        lambda host, port, type=None: [(2, 1, 6, '', ('93.184.216.34', 8002))],
    )

    def _forward(request: httpx.Request) -> httpx.Response:
        with TestClient(multi_domain_rag_api.app) as inner:
            resp = inner.request(
                method=request.method,
                url=str(request.url.raw_path.decode('utf-8')),
                headers=dict(request.headers),
                content=request.content,
            )
            return httpx.Response(resp.status_code, headers=dict(resp.headers), content=resp.content)

    mock_http = httpx.Client(transport=httpx.MockTransport(_forward))

    sys_med_post = SimpleNamespace(
        endpoint_url='https://demo-external.example.com/medical/ask',
        http_method='POST',
        auth_type='api_key_header',
        auth_header_name='X-API-Key',
        encrypted_credentials=security.encrypt_secret_dict({'api_key': 'careplus-med-2026'}),
        headers_json='{}',
        request_template_json='{"query":"{{query}}","top_k":2}',
        query_param_name=None,
        query_field='query',
        answer_field='answer',
        contexts_field='contexts',
        context_text_field=None,
        sources_field='sources',
        session_id_field='session_id',
        token_usage_field='usage',
        cost_field=None,
        timeout_seconds=10.0,
        top_k_default=2,
        input_cost_per_1k=None,
        output_cost_per_1k=None,
    )
    res1 = external_connector.invoke_external_rag(sys_med_post, 'fasting blood glucose', http_client=mock_http)
    assert res1['success'] is True and '10 to 12 hours' in res1['answer']
    assert res1['contexts'][0]['page_number'] == 7

    sys_med_get = SimpleNamespace(
        endpoint_url='https://demo-external.example.com/medical/consult',
        http_method='GET',
        auth_type='none',
        auth_header_name=None,
        encrypted_credentials=None,
        headers_json='{}',
        request_template_json=None,
        query_param_name='q',
        query_field='q',
        answer_field='reply',
        contexts_field='evidence',
        context_text_field='passage',
        sources_field='citations',
        session_id_field=None,
        token_usage_field=None,
        cost_field=None,
        timeout_seconds=10.0,
        top_k_default=2,
        input_cost_per_1k=None,
        output_cost_per_1k=None,
    )
    res2 = external_connector.invoke_external_rag(sys_med_get, 'tele-consultation refund', http_client=mock_http)
    assert res2['success'] is True and '100% refund' in res2['answer']
    assert res2['contexts'][0]['page_number'] == 4

    sys_bank_post = SimpleNamespace(
        endpoint_url='https://demo-external.example.com/banking/chat',
        http_method='POST',
        auth_type='bearer',
        auth_header_name=None,
        encrypted_credentials=security.encrypt_secret_dict({'api_key': 'fintrust-bank-2026'}),
        headers_json='{}',
        request_template_json='{"prompt":"{{query}}","max_chunks":2,"session_id":"{{session_id}}"}',
        query_param_name=None,
        query_field='prompt',
        answer_field='result.message',
        contexts_field='result.snippets',
        context_text_field='text',
        sources_field='meta.refs',
        session_id_field='meta.session',
        token_usage_field='usage',
        cost_field=None,
        timeout_seconds=10.0,
        top_k_default=2,
        input_cost_per_1k=None,
        output_cost_per_1k=None,
    )
    res3 = external_connector.invoke_external_rag(sys_bank_post, 'Personal Loan credit score', http_client=mock_http)
    assert res3['success'] is True and '720' in res3['answer']
    assert res3['sources'][0]['page_number'] == 8

