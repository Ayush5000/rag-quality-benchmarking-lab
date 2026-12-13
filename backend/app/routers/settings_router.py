from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import config
from app.database import get_database_url, get_db
from app.dependencies import current_user
from app.models import (
    BenchmarkRun,
    Chunk,
    Dataset,
    DatasetQuestion,
    Document,
    FailureRecord,
    QuestionResult,
    RagSystem,
    Report,
    User,
    UserSetting,
)
from app.schemas import UserSettingsPayload
from app.services.email_notifier import send_login_notification
from app.services.embeddings import active_similarity_backend
from app.services.evaluator import METRIC_METHODOLOGY
from app.services.llm_judge import evaluate_with_llm_judge
from app.services.security import (
    SSRFBlockedError,
    decrypt_secret_str,
    encrypt_secret_str,
    mask_secret,
    validate_external_url,
)

router = APIRouter(tags=['Settings & Methodology'])


def _get_or_create_settings(db: Session, user_id: int) -> UserSetting:
    s = db.query(UserSetting).filter(UserSetting.user_id == user_id).first()
    if s:
        return s
    s = UserSetting(user_id=user_id)
    db.add(s)
    db.flush()
    return s


def _serialize_settings(user_row: User, s: UserSetting) -> dict:
    raw_key = decrypt_secret_str(s.llm_judge_api_key_enc)
    raw_smtp_pw = decrypt_secret_str(s.smtp_password_enc)
    return {
        'username': user_row.username,
        'email': user_row.email,
        'full_name': user_row.full_name,
        'llm_judge_enabled': bool(s.llm_judge_enabled),
        'llm_judge_base_url': s.llm_judge_base_url,
        'llm_judge_model': s.llm_judge_model,
        'has_llm_judge_api_key': bool(raw_key),
        'masked_llm_judge_api_key': mask_secret(raw_key),
        'input_cost_per_1k': s.input_cost_per_1k,
        'output_cost_per_1k': s.output_cost_per_1k,
        'correctness_threshold': s.correctness_threshold,
        'faithfulness_threshold': s.faithfulness_threshold,
        'relevance_threshold': s.relevance_threshold,
        'smtp_enabled': bool(s.smtp_enabled),
        'smtp_host': s.smtp_host or 'smtp.gmail.com',
        'smtp_port': s.smtp_port or 587,
        'smtp_user': s.smtp_user or '',
        'smtp_from': s.smtp_from or '',
        'has_smtp_password': bool(raw_smtp_pw),
        'masked_smtp_password': mask_secret(raw_smtp_pw),
        'environment': {
            'app_env': config.APP_ENV,
            'similarity_backend': active_similarity_backend(),
            'allow_local_integrations': config.ALLOW_LOCAL_INTEGRATIONS,
        },
    }


@router.get('/settings')
def get_settings(user=Depends(current_user), db: Session = Depends(get_db)):
    user_row = db.query(User).filter(User.id == user['id']).first()
    s = _get_or_create_settings(db, user['id'])
    return _serialize_settings(user_row, s)


@router.put('/settings')
def update_settings(payload: UserSettingsPayload, user=Depends(current_user), db: Session = Depends(get_db)):
    user_row = db.query(User).filter(User.id == user['id']).first()
    s = _get_or_create_settings(db, user['id'])

    if payload.username is not None:
        conflict = (
            db.query(User)
            .filter(func.lower(User.username) == payload.username.lower(), User.id != user_row.id)
            .first()
        )
        if conflict:
            raise HTTPException(409, 'Username already exists.')
        user_row.username = payload.username

    if payload.full_name is not None:
        user_row.full_name = payload.full_name.strip() or None

    if payload.llm_judge_base_url:
        try:
            validate_external_url(payload.llm_judge_base_url.strip())
        except SSRFBlockedError as exc:
            raise HTTPException(422, str(exc))

    s.llm_judge_enabled = payload.llm_judge_enabled
    s.llm_judge_base_url = (payload.llm_judge_base_url or '').strip() or None
    s.llm_judge_model = (payload.llm_judge_model or '').strip() or None
    if payload.clear_llm_judge_api_key:
        s.llm_judge_api_key_enc = None
    elif payload.llm_judge_api_key and payload.llm_judge_api_key.strip():
        s.llm_judge_api_key_enc = encrypt_secret_str(payload.llm_judge_api_key.strip())

    s.input_cost_per_1k = payload.input_cost_per_1k
    s.output_cost_per_1k = payload.output_cost_per_1k
    s.correctness_threshold = payload.correctness_threshold
    s.faithfulness_threshold = payload.faithfulness_threshold
    s.relevance_threshold = payload.relevance_threshold
    s.smtp_enabled = payload.smtp_enabled
    s.smtp_host = (payload.smtp_host or '').strip() or None
    s.smtp_port = payload.smtp_port
    s.smtp_user = (payload.smtp_user or '').strip() or None
    s.smtp_from = (payload.smtp_from or '').strip() or None
    if payload.clear_smtp_password:
        s.smtp_password_enc = None
    elif payload.smtp_password and payload.smtp_password.strip():
        s.smtp_password_enc = encrypt_secret_str(payload.smtp_password.strip())
    db.flush()
    return _serialize_settings(user_row, s)


@router.post('/settings/test-email')
def test_email_alert(user=Depends(current_user), db: Session = Depends(get_db)):
    s = _get_or_create_settings(db, user['id'])
    smtp_override = None
    if s.smtp_enabled:
        smtp_override = {
            'smtp_enabled': s.smtp_enabled,
            'smtp_host': s.smtp_host,
            'smtp_port': s.smtp_port,
            'smtp_user': s.smtp_user,
            'smtp_password': decrypt_secret_str(s.smtp_password_enc),
            'smtp_from': s.smtp_from,
        }
    return send_login_notification(user['email'], smtp_override=smtp_override, is_test=True)


@router.get('/database/summary')
def database_summary(user=Depends(current_user), db: Session = Depends(get_db)):
    db_url = get_database_url()
    engine_type = 'SQLite' if db_url.startswith('sqlite') else 'PostgreSQL'
    uid = user['id']

    total_users_registered = db.query(func.count(User.id)).scalar() or 0
    docs_cnt = db.query(func.count(Document.id)).filter(Document.user_id == uid).scalar() or 0
    chunks_cnt = (
        db.query(func.count(Chunk.id))
        .join(Document, Document.id == Chunk.document_id)
        .filter(Document.user_id == uid)
        .scalar()
        or 0
    )
    sys_cnt = db.query(func.count(RagSystem.id)).filter(RagSystem.user_id == uid).scalar() or 0
    ds_cnt = db.query(func.count(Dataset.id)).filter(Dataset.user_id == uid).scalar() or 0
    q_cnt = (
        db.query(func.count(DatasetQuestion.id))
        .join(Dataset, Dataset.id == DatasetQuestion.dataset_id)
        .filter(Dataset.user_id == uid)
        .scalar()
        or 0
    )
    runs_cnt = db.query(func.count(BenchmarkRun.id)).filter(BenchmarkRun.user_id == uid).scalar() or 0
    qres_cnt = (
        db.query(func.count(QuestionResult.id))
        .join(BenchmarkRun, BenchmarkRun.id == QuestionResult.benchmark_run_id)
        .filter(BenchmarkRun.user_id == uid)
        .scalar()
        or 0
    )
    fail_cnt = db.query(func.count(FailureRecord.id)).filter(FailureRecord.user_id == uid).scalar() or 0
    rep_cnt = db.query(func.count(Report.id)).filter(Report.user_id == uid).scalar() or 0

    recent_questions = (
        db.query(DatasetQuestion, Dataset.name)
        .join(Dataset, Dataset.id == DatasetQuestion.dataset_id)
        .filter(Dataset.user_id == uid)
        .order_by(DatasetQuestion.id.desc())
        .limit(15)
        .all()
    )
    recent_docs = (
        db.query(Document)
        .filter(Document.user_id == uid)
        .order_by(Document.id.desc())
        .limit(15)
        .all()
    )
    user_row = db.query(User).filter(User.id == uid).first()

    return {
        'engine': engine_type,
        'storage_location': db_url.replace('sqlite:///', '') if engine_type == 'SQLite' else 'PostgreSQL DSN',
        'total_registered_users': total_users_registered,
        'current_user': {'id': uid, 'email': user['email'], 'created_at': user.get('created_at')},
        'tables': [
            {'table': 'users', 'scope': 'global_auth', 'rows': total_users_registered},
            {'table': 'documents', 'scope': 'user_scoped', 'rows': docs_cnt},
            {'table': 'chunks', 'scope': 'user_scoped', 'rows': chunks_cnt},
            {'table': 'rag_systems', 'scope': 'user_scoped', 'rows': sys_cnt},
            {'table': 'datasets', 'scope': 'user_scoped', 'rows': ds_cnt},
            {'table': 'dataset_questions', 'scope': 'user_scoped', 'rows': q_cnt},
            {'table': 'benchmark_runs', 'scope': 'user_scoped', 'rows': runs_cnt},
            {'table': 'question_results', 'scope': 'user_scoped', 'rows': qres_cnt},
            {'table': 'failure_records', 'scope': 'user_scoped', 'rows': fail_cnt},
            {'table': 'reports', 'scope': 'user_scoped', 'rows': rep_cnt},
        ],
        'stored_users_preview': [
            {
                'id': user_row.id,
                'username': user_row.username,
                'email': user_row.email,
                'full_name': user_row.full_name,
                'created_at': user_row.created_at.isoformat() if user_row.created_at else None,
            }
        ]
        if user_row
        else [],
        'stored_questions_preview': [
            {
                'id': dq.id,
                'dataset_name': ds_name,
                'question': dq.question,
                'expected_answer': dq.expected_answer,
            }
            for dq, ds_name in recent_questions
        ],
        'stored_documents_preview': [
            {
                'id': d.id,
                'filename': d.display_name or d.filename,
                'characters_extracted': d.characters_extracted,
                'total_chunks': d.total_chunks,
                'created_at': d.created_at.isoformat() if d.created_at else None,
            }
            for d in recent_docs
        ],
    }


@router.post('/settings/test-judge')
def test_llm_judge(user=Depends(current_user), db: Session = Depends(get_db)):
    s = _get_or_create_settings(db, user['id'])
    api_key = decrypt_secret_str(s.llm_judge_api_key_enc)
    if not s.llm_judge_base_url or not s.llm_judge_model or not api_key:
        raise HTTPException(422, 'Save LLM judge base URL, model, and API key before testing.')

    res = evaluate_with_llm_judge(
        base_url=s.llm_judge_base_url,
        api_key=api_key,
        model=s.llm_judge_model,
        question='What is the refund period?',
        actual_answer='Customers can request a refund within 7 days.',
        expected_answer='7 days.',
        retrieved_contexts=['Customers can request a refund within 7 days of delivery.'],
    )
    return res


@router.get('/methodology')
def get_methodology(user=Depends(current_user)):
    return {
        'similarity_backend': active_similarity_backend(),
        'metrics': METRIC_METHODOLOGY,
    }


@router.get('/security/status')
def security_status(user=Depends(current_user), db: Session = Depends(get_db)):
    s = _get_or_create_settings(db, user['id'])
    return {
        'authentication': 'enabled',
        'user_isolation': 'enabled',
        'credential_encryption': 'fernet_aes128_cbc_hmac',
        'ssrf_protection': 'enabled',
        'allow_local_integrations': config.ALLOW_LOCAL_INTEGRATIONS,
        'llm_judge': 'configured' if (s.llm_judge_enabled and s.llm_judge_api_key_enc) else 'not_configured',
        'similarity_backend': active_similarity_backend(),
    }
