import json
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user, ensure_builtin_rag_system
from app.models import PlaygroundMessage, PlaygroundSession, RagSystem
from app.schemas import PlaygroundQueryRequest, PlaygroundSessionCreate
from app.services.benchmark_runner import run_builtin_rag
from app.services.external_connector import invoke_external_rag
from app.services.security import enforce_rate_limit

router = APIRouter(prefix='/playground', tags=['RAG Playground'])


def _serialize_session(sess: PlaygroundSession) -> dict:
    return {
        'id': sess.id,
        'rag_system_id': sess.rag_system_id,
        'title': sess.title,
        'external_session_id': sess.external_session_id,
        'created_at': sess.created_at.isoformat() if sess.created_at else None,
        'updated_at': sess.updated_at.isoformat() if sess.updated_at else None,
    }


def _serialize_message(msg: PlaygroundMessage) -> dict:
    return {
        'id': msg.id,
        'session_id': msg.session_id,
        'role': msg.role,
        'content': msg.content,
        'contexts': json.loads(msg.contexts_json) if msg.contexts_json else [],
        'citations': json.loads(msg.citations_json) if msg.citations_json else [],
        'latency_ms': msg.latency_ms,
        'http_status': msg.http_status,
        'raw_response_preview': msg.raw_response_preview,
        'error_message': msg.error_message,
        'token_usage': json.loads(msg.token_usage_json) if msg.token_usage_json else None,
        'created_at': msg.created_at.isoformat() if msg.created_at else None,
    }


@router.get('/sessions')
def list_sessions(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(PlaygroundSession)
        .filter(PlaygroundSession.user_id == user['id'])
        .order_by(PlaygroundSession.updated_at.desc(), PlaygroundSession.id.desc())
        .all()
    )
    return {'sessions': [_serialize_session(r) for r in rows]}


@router.post('/sessions', status_code=201)
def create_session(payload: PlaygroundSessionCreate, user=Depends(current_user), db: Session = Depends(get_db)):
    if payload.rag_system_id is not None:
        sys_obj = db.query(RagSystem).filter(RagSystem.id == payload.rag_system_id, RagSystem.user_id == user['id']).first()
        if not sys_obj:
            raise HTTPException(404, 'RAG system not found.')
    ext_sid = (payload.external_session_id or '').strip() or f'pg-{secrets.token_hex(6)}'
    sess = PlaygroundSession(
        user_id=user['id'],
        rag_system_id=payload.rag_system_id,
        title=payload.title.strip(),
        external_session_id=ext_sid,
    )
    db.add(sess)
    db.flush()
    return {'session': _serialize_session(sess)}


@router.get('/sessions/{session_id}/messages')
def get_session_messages(session_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    sess = (
        db.query(PlaygroundSession)
        .filter(PlaygroundSession.id == session_id, PlaygroundSession.user_id == user['id'])
        .first()
    )
    if not sess:
        raise HTTPException(404, 'Playground session not found.')
    msgs = (
        db.query(PlaygroundMessage)
        .filter(PlaygroundMessage.session_id == sess.id)
        .order_by(PlaygroundMessage.id.asc())
        .all()
    )
    return {'session': _serialize_session(sess), 'messages': [_serialize_message(m) for m in msgs]}


@router.delete('/sessions/{session_id}')
def delete_session(session_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    sess = (
        db.query(PlaygroundSession)
        .filter(PlaygroundSession.id == session_id, PlaygroundSession.user_id == user['id'])
        .first()
    )
    if not sess:
        raise HTTPException(404, 'Playground session not found.')
    db.delete(sess)
    return {'status': 'deleted', 'id': session_id}


@router.post('/query')
def playground_query(payload: PlaygroundQueryRequest, user=Depends(current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(f'pg_query:{user["id"]}', max_attempts=60, window_seconds=300)

    if payload.rag_system_id is not None:
        rag_sys = (
            db.query(RagSystem)
            .filter(RagSystem.id == payload.rag_system_id, RagSystem.user_id == user['id'])
            .first()
        )
        if not rag_sys:
            raise HTTPException(404, 'RAG system not found.')
    else:
        rag_sys = ensure_builtin_rag_system(db, user['id'])

    if payload.session_id is not None:
        sess = (
            db.query(PlaygroundSession)
            .filter(PlaygroundSession.id == payload.session_id, PlaygroundSession.user_id == user['id'])
            .first()
        )
        if not sess:
            raise HTTPException(404, 'Playground session not found.')
    else:
        ext_sid = (payload.external_session_id or '').strip() or f'pg-{secrets.token_hex(6)}'
        sess = PlaygroundSession(
            user_id=user['id'],
            rag_system_id=rag_sys.id,
            title=payload.query[:60],
            external_session_id=ext_sid,
        )
        db.add(sess)
        db.flush()

    if payload.external_session_id:
        sess.external_session_id = payload.external_session_id.strip()

    user_msg = PlaygroundMessage(
        session_id=sess.id,
        user_id=user['id'],
        role='user',
        content=payload.query,
    )
    db.add(user_msg)
    db.flush()

    if rag_sys.system_type == 'builtin_local':
        res = run_builtin_rag(
            db,
            user['id'],
            payload.query,
            top_k=payload.top_k,
            filename=payload.filename,
            technique=rag_sys.retrieval_technique or 'tfidf_cosine',
        )
    else:
        res = invoke_external_rag(
            rag_sys,
            payload.query,
            session_id=sess.external_session_id,
            top_k=payload.top_k,
        )
        if res.get('session_id'):
            sess.external_session_id = res['session_id']

    sess.updated_at = datetime.now(timezone.utc)

    assistant_msg = PlaygroundMessage(
        session_id=sess.id,
        user_id=user['id'],
        role='assistant' if res['success'] else 'error',
        content=res.get('answer') or (res.get('error_message') or 'Request failed'),
        contexts_json=json.dumps(res.get('contexts') or []),
        citations_json=json.dumps(res.get('sources') or []),
        latency_ms=res.get('latency_ms'),
        http_status=res.get('http_status'),
        raw_response_preview=res.get('raw_response_preview'),
        error_message=res.get('error_message'),
        token_usage_json=json.dumps(res.get('token_usage')) if res.get('token_usage') else None,
    )
    db.add(assistant_msg)
    db.flush()

    return {
        'session': _serialize_session(sess),
        'system': {'id': rag_sys.id, 'name': rag_sys.name, 'system_type': rag_sys.system_type},
        'success': res['success'],
        'error_type': res.get('error_type'),
        'error_message': res.get('error_message'),
        'user_message': _serialize_message(user_msg),
        'response_message': _serialize_message(assistant_msg),
        'estimated_cost_usd': res.get('estimated_cost_usd'),
    }
