import json
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user, ensure_builtin_rag_system
from app.models import RagSystem
from app.schemas import RagSystemPayload, TestConnectionRequest
from app.services.benchmark_runner import run_builtin_rag
from app.services.external_connector import invoke_external_rag
from app.services.security import (
    SSRFBlockedError,
    decrypt_secret_dict,
    encrypt_secret_dict,
    enforce_rate_limit,
    mask_secret,
    validate_external_url,
)

router = APIRouter(prefix='/rag-systems', tags=['RAG Systems & Integrations'])


def serialize_rag_system(sys_obj: RagSystem) -> dict:
    creds = decrypt_secret_dict(sys_obj.encrypted_credentials)
    secret_val = creds.get('token') or creds.get('api_key') or creds.get('value') or ''
    headers = {}
    if sys_obj.headers_json:
        try:
            headers = json.loads(sys_obj.headers_json)
        except Exception:
            headers = {}
    template = None
    if sys_obj.request_template_json:
        try:
            template = json.loads(sys_obj.request_template_json)
        except Exception:
            template = None

    return {
        'id': sys_obj.id,
        'name': sys_obj.name,
        'description': sys_obj.description,
        'system_type': sys_obj.system_type,
        'retrieval_technique': sys_obj.retrieval_technique or 'tfidf_cosine',
        'endpoint_url': sys_obj.endpoint_url,
        'http_method': sys_obj.http_method,
        'auth_type': sys_obj.auth_type,
        'auth_header_name': sys_obj.auth_header_name,
        'has_credentials': bool(secret_val),
        'masked_credential': mask_secret(secret_val),
        'headers': headers,
        'request_template': template,
        'query_param_name': sys_obj.query_param_name,
        'query_field': sys_obj.query_field,
        'answer_field': sys_obj.answer_field,
        'contexts_field': sys_obj.contexts_field,
        'context_text_field': sys_obj.context_text_field,
        'sources_field': sys_obj.sources_field,
        'session_id_field': sys_obj.session_id_field,
        'token_usage_field': sys_obj.token_usage_field,
        'cost_field': sys_obj.cost_field,
        'timeout_seconds': sys_obj.timeout_seconds,
        'top_k_default': sys_obj.top_k_default,
        'input_cost_per_1k': sys_obj.input_cost_per_1k,
        'output_cost_per_1k': sys_obj.output_cost_per_1k,
        'last_tested_at': sys_obj.last_tested_at.isoformat() if sys_obj.last_tested_at else None,
        'last_test_status': sys_obj.last_test_status,
        'last_test_latency_ms': sys_obj.last_test_latency_ms,
        'last_test_error': sys_obj.last_test_error,
        'created_at': sys_obj.created_at.isoformat() if sys_obj.created_at else None,
    }


def _validate_external_payload(payload: RagSystemPayload):
    if payload.system_type == 'external_api':
        if not payload.endpoint_url or not payload.endpoint_url.strip():
            raise HTTPException(422, 'Endpoint URL is required for external API integrations.')
        try:
            validate_external_url(payload.endpoint_url)
        except SSRFBlockedError as exc:
            raise HTTPException(422, str(exc))


@router.get('')
def list_rag_systems(user=Depends(current_user), db: Session = Depends(get_db)):
    ensure_builtin_rag_system(db, user['id'])
    rows = (
        db.query(RagSystem)
        .filter(RagSystem.user_id == user['id'])
        .order_by(RagSystem.system_type.asc(), RagSystem.id.desc())
        .all()
    )
    return {'total_systems': len(rows), 'systems': [serialize_rag_system(r) for r in rows]}


@router.post('', status_code=201)
def create_rag_system(payload: RagSystemPayload, user=Depends(current_user), db: Session = Depends(get_db)):
    _validate_external_payload(payload)
    enc_creds = None
    if payload.api_key and payload.api_key.strip():
        enc_creds = encrypt_secret_dict({'api_key': payload.api_key.strip()})

    sys_obj = RagSystem(
        user_id=user['id'],
        name=payload.name.strip(),
        description=(payload.description or '').strip() or None,
        system_type=payload.system_type,
        retrieval_technique=payload.retrieval_technique,
        endpoint_url=payload.endpoint_url.strip() if payload.endpoint_url else None,
        http_method=payload.http_method if payload.system_type == 'external_api' else 'LOCAL',
        auth_type=payload.auth_type,
        auth_header_name=(payload.auth_header_name or '').strip() or None,
        encrypted_credentials=enc_creds,
        headers_json=json.dumps(payload.headers or {}),
        request_template_json=json.dumps(payload.request_template) if payload.request_template is not None else None,
        query_param_name=(payload.query_param_name or '').strip() or None,
        query_field=payload.query_field.strip(),
        answer_field=payload.answer_field.strip(),
        contexts_field=(payload.contexts_field or '').strip() or None,
        context_text_field=(payload.context_text_field or '').strip() or None,
        sources_field=(payload.sources_field or '').strip() or None,
        session_id_field=(payload.session_id_field or '').strip() or None,
        token_usage_field=(payload.token_usage_field or '').strip() or None,
        cost_field=(payload.cost_field or '').strip() or None,
        timeout_seconds=payload.timeout_seconds,
        top_k_default=payload.top_k_default,
        input_cost_per_1k=payload.input_cost_per_1k,
        output_cost_per_1k=payload.output_cost_per_1k,
    )
    db.add(sys_obj)
    db.flush()
    return {'system': serialize_rag_system(sys_obj)}


@router.put('/{system_id}')
def update_rag_system(
    system_id: int,
    payload: RagSystemPayload,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    sys_obj = db.query(RagSystem).filter(RagSystem.id == system_id, RagSystem.user_id == user['id']).first()
    if not sys_obj:
        raise HTTPException(404, 'RAG system not found.')
    _validate_external_payload(payload)

    sys_obj.name = payload.name.strip()
    sys_obj.description = (payload.description or '').strip() or None
    if sys_obj.system_type == 'builtin_local':
        sys_obj.retrieval_technique = payload.retrieval_technique
    else:
        sys_obj.endpoint_url = payload.endpoint_url.strip() if payload.endpoint_url else None
        sys_obj.http_method = payload.http_method
        sys_obj.auth_type = payload.auth_type
        sys_obj.auth_header_name = (payload.auth_header_name or '').strip() or None
        if payload.api_key and payload.api_key.strip():
            sys_obj.encrypted_credentials = encrypt_secret_dict({'api_key': payload.api_key.strip()})
        elif payload.auth_type == 'none':
            sys_obj.encrypted_credentials = None
        sys_obj.headers_json = json.dumps(payload.headers or {})
        sys_obj.request_template_json = (
            json.dumps(payload.request_template) if payload.request_template is not None else None
        )
        sys_obj.query_param_name = (payload.query_param_name or '').strip() or None
        sys_obj.query_field = payload.query_field.strip()
        sys_obj.answer_field = payload.answer_field.strip()
        sys_obj.contexts_field = (payload.contexts_field or '').strip() or None
        sys_obj.context_text_field = (payload.context_text_field or '').strip() or None
        sys_obj.sources_field = (payload.sources_field or '').strip() or None
        sys_obj.session_id_field = (payload.session_id_field or '').strip() or None
        sys_obj.token_usage_field = (payload.token_usage_field or '').strip() or None
        sys_obj.cost_field = (payload.cost_field or '').strip() or None
    sys_obj.timeout_seconds = payload.timeout_seconds
    sys_obj.top_k_default = payload.top_k_default
    sys_obj.input_cost_per_1k = payload.input_cost_per_1k
    sys_obj.output_cost_per_1k = payload.output_cost_per_1k
    db.flush()
    return {'system': serialize_rag_system(sys_obj)}


@router.delete('/{system_id}')
def delete_rag_system(system_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    sys_obj = db.query(RagSystem).filter(RagSystem.id == system_id, RagSystem.user_id == user['id']).first()
    if not sys_obj:
        raise HTTPException(404, 'RAG system not found.')
    if sys_obj.system_type == 'builtin_local':
        raise HTTPException(400, 'The built-in local RAG baseline cannot be deleted.')
    db.delete(sys_obj)
    return {'status': 'deleted', 'id': system_id}


@router.post('/{system_id}/test')
def test_rag_system(
    system_id: int,
    payload: TestConnectionRequest | None = None,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(f'test_sys:{user["id"]}', max_attempts=30, window_seconds=300)
    sys_obj = db.query(RagSystem).filter(RagSystem.id == system_id, RagSystem.user_id == user['id']).first()
    if not sys_obj:
        raise HTTPException(404, 'RAG system not found.')

    test_query = payload.test_query if payload else 'What is your refund period?'
    if sys_obj.system_type == 'builtin_local':
        res = run_builtin_rag(
            db,
            user['id'],
            test_query,
            top_k=sys_obj.top_k_default,
            technique=sys_obj.retrieval_technique or 'tfidf_cosine',
        )
    else:
        res = invoke_external_rag(sys_obj, test_query, top_k=sys_obj.top_k_default)

    sys_obj.last_tested_at = datetime.now(timezone.utc)
    sys_obj.last_test_status = 'healthy' if res['success'] else 'failed'
    sys_obj.last_test_latency_ms = res.get('latency_ms')
    sys_obj.last_test_error = res.get('error_message')
    db.flush()

    return {
        'ok': res['success'],
        'http_status': res.get('http_status'),
        'latency_ms': res.get('latency_ms'),
        'error_type': res.get('error_type'),
        'error_message': res.get('error_message'),
        'extracted_answer': res.get('answer'),
        'extracted_contexts': res.get('contexts'),
        'extracted_sources': res.get('sources'),
        'token_usage': res.get('token_usage'),
        'raw_response_preview': res.get('raw_response_preview'),
        'system': serialize_rag_system(sys_obj),
    }


@router.post('/test-draft')
def test_draft_connection(payload: RagSystemPayload, user=Depends(current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(f'test_draft:{user["id"]}', max_attempts=30, window_seconds=300)
    _validate_external_payload(payload)
    enc = encrypt_secret_dict({'api_key': payload.api_key.strip()}) if payload.api_key else None
    temp_sys = SimpleNamespace(
        system_type=payload.system_type,
        retrieval_technique=payload.retrieval_technique,
        endpoint_url=payload.endpoint_url,
        http_method=payload.http_method,
        auth_type=payload.auth_type,
        auth_header_name=payload.auth_header_name,
        encrypted_credentials=enc,
        headers_json=json.dumps(payload.headers or {}),
        request_template_json=json.dumps(payload.request_template) if payload.request_template is not None else None,
        query_param_name=payload.query_param_name,
        query_field=payload.query_field,
        answer_field=payload.answer_field,
        contexts_field=payload.contexts_field,
        context_text_field=payload.context_text_field,
        sources_field=payload.sources_field,
        session_id_field=payload.session_id_field,
        token_usage_field=payload.token_usage_field,
        cost_field=payload.cost_field,
        timeout_seconds=payload.timeout_seconds,
        top_k_default=payload.top_k_default,
        input_cost_per_1k=payload.input_cost_per_1k,
        output_cost_per_1k=payload.output_cost_per_1k,
    )
    if payload.system_type == 'builtin_local':
        res = run_builtin_rag(
            db,
            user['id'],
            'What is your refund period?',
            top_k=payload.top_k_default,
            technique=payload.retrieval_technique,
        )
    else:
        res = invoke_external_rag(temp_sys, 'What is your refund period?', top_k=payload.top_k_default)
    return {
        'ok': res['success'],
        'http_status': res.get('http_status'),
        'latency_ms': res.get('latency_ms'),
        'error_type': res.get('error_type'),
        'error_message': res.get('error_message'),
        'extracted_answer': res.get('answer'),
        'extracted_contexts': res.get('contexts'),
        'extracted_sources': res.get('sources'),
        'token_usage': res.get('token_usage'),
        'raw_response_preview': res.get('raw_response_preview'),
    }
