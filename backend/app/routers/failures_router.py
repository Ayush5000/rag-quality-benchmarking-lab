import json
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user
from app.models import BenchmarkRun, FailureRecord, QuestionResult

router = APIRouter(prefix='/failures', tags=['Failure Analysis'])


def _loads(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


@router.get('')
def list_failures(
    category: str | None = None,
    severity: str | None = None,
    classification_method: str | None = None,
    rag_system_id: int | None = None,
    benchmark_run_id: int | None = None,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(FailureRecord, QuestionResult, BenchmarkRun)
        .join(QuestionResult, QuestionResult.id == FailureRecord.question_result_id)
        .join(BenchmarkRun, BenchmarkRun.id == FailureRecord.benchmark_run_id)
        .filter(FailureRecord.user_id == user['id'])
    )
    if category:
        q = q.filter(FailureRecord.category == category)
    if severity:
        q = q.filter(FailureRecord.severity == severity)
    if classification_method:
        q = q.filter(FailureRecord.classification_method == classification_method)
    if rag_system_id is not None:
        q = q.filter(FailureRecord.rag_system_id == rag_system_id)
    if benchmark_run_id is not None:
        q = q.filter(FailureRecord.benchmark_run_id == benchmark_run_id)

    rows = q.order_by(FailureRecord.id.desc()).limit(300).all()

    # Category counts across user's failures
    all_user_failures = db.query(FailureRecord.category).filter(FailureRecord.user_id == user['id']).all()
    category_counts: dict[str, int] = {}
    for (cat,) in all_user_failures:
        category_counts[cat] = category_counts.get(cat, 0) + 1

    items = []
    for fail, qr, run in rows:
        items.append({
            'id': fail.id,
            'benchmark_run_id': fail.benchmark_run_id,
            'question_result_id': fail.question_result_id,
            'rag_system_id': fail.rag_system_id,
            'system_name': run.system_name_snapshot,
            'dataset_name': run.dataset_name_snapshot,
            'category': fail.category,
            'severity': fail.severity,
            'classification_method': fail.classification_method,
            'reason': fail.reason,
            'evidence': _loads(fail.evidence_json, {}),
            'question': qr.question,
            'expected_answer': qr.expected_answer,
            'actual_answer': qr.actual_answer,
            'retrieved_contexts': _loads(qr.retrieved_contexts_json, []),
            'citations': _loads(qr.citations_json, []),
            'latency_ms': qr.latency_ms,
            'http_status': qr.http_status,
            'error_message': qr.error_message,
            'metrics': _loads(qr.metrics_json, {}),
            'created_at': fail.created_at.isoformat() if fail.created_at else None,
        })

    return {
        'total_failures': len(items),
        'category_counts': category_counts,
        'failures': items,
    }
