import json
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user, ensure_builtin_rag_system
from app.models import (
    BenchmarkRun,
    Chunk,
    Dataset,
    Document,
    EvaluationRun,
    FailureRecord,
    QuestionResult,
    RagSystem,
)

router = APIRouter(tags=['Dashboard'])


def _loads(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


@router.get('/dashboard')
def dashboard(user=Depends(current_user), db: Session = Depends(get_db)):
    ensure_builtin_rag_system(db, user['id'])

    total_systems = db.query(func.count(RagSystem.id)).filter(RagSystem.user_id == user['id']).scalar() or 0
    total_datasets = db.query(func.count(Dataset.id)).filter(Dataset.user_id == user['id']).scalar() or 0
    total_docs = db.query(func.count(Document.id)).filter(Document.user_id == user['id']).scalar() or 0
    total_chunks = (
        db.query(func.count(Chunk.id))
        .join(Document, Document.id == Chunk.document_id)
        .filter(Document.user_id == user['id'])
        .scalar()
        or 0
    )

    bench_runs = (
        db.query(BenchmarkRun)
        .filter(BenchmarkRun.user_id == user['id'])
        .order_by(BenchmarkRun.id.desc())
        .all()
    )
    legacy_runs_count = (
        db.query(func.count(EvaluationRun.id)).filter(EvaluationRun.user_id == user['id']).scalar() or 0
    )
    legacy_avg_lat = (
        db.query(func.avg(EvaluationRun.latency_ms)).filter(EvaluationRun.user_id == user['id']).scalar()
    )

    total_questions_tested = sum(r.completed_questions for r in bench_runs)
    correctness_vals = []
    latency_vals = []
    for r in bench_runs:
        sm = _loads(r.summary_metrics_json, {})
        if sm.get('avg_correctness') is not None:
            correctness_vals.append(float(sm['avg_correctness']))
        if sm.get('avg_latency_ms') is not None:
            latency_vals.append(float(sm['avg_latency_ms']))

    avg_correctness = round(sum(correctness_vals) / len(correctness_vals), 4) if correctness_vals else None
    avg_latency_ms = (
        round(sum(latency_vals) / len(latency_vals), 2)
        if latency_vals
        else (round(float(legacy_avg_lat), 2) if legacy_avg_lat else None)
    )

    recent_runs = [
        {
            'id': r.id,
            'system_name': r.system_name_snapshot,
            'dataset_name': r.dataset_name_snapshot,
            'status': r.status,
            'total_questions': r.total_questions,
            'completed_questions': r.completed_questions,
            'failed_questions': r.failed_questions,
            'summary_metrics': _loads(r.summary_metrics_json, {}),
            'created_at': r.created_at.isoformat() if r.created_at else None,
        }
        for r in bench_runs[:8]
    ]

    failure_rows = (
        db.query(FailureRecord, QuestionResult, BenchmarkRun)
        .join(QuestionResult, QuestionResult.id == FailureRecord.question_result_id)
        .join(BenchmarkRun, BenchmarkRun.id == FailureRecord.benchmark_run_id)
        .filter(FailureRecord.user_id == user['id'])
        .order_by(FailureRecord.id.desc())
        .limit(6)
        .all()
    )
    latest_failures = [
        {
            'id': f.id,
            'benchmark_run_id': f.benchmark_run_id,
            'system_name': run.system_name_snapshot,
            'category': f.category,
            'severity': f.severity,
            'classification_method': f.classification_method,
            'reason': f.reason,
            'question': qr.question,
            'created_at': f.created_at.isoformat() if f.created_at else None,
        }
        for f, qr, run in failure_rows
    ]

    # System comparison overview (latest run per system)
    seen_sys = set()
    system_overview = []
    for r in bench_runs:
        key = r.rag_system_id if r.rag_system_id is not None else r.system_name_snapshot
        if key in seen_sys:
            continue
        seen_sys.add(key)
        sm = _loads(r.summary_metrics_json, {})
        system_overview.append({
            'system_name': r.system_name_snapshot,
            'dataset_name': r.dataset_name_snapshot,
            'run_id': r.id,
            'avg_correctness': sm.get('avg_correctness'),
            'avg_faithfulness': sm.get('avg_faithfulness'),
            'avg_answer_relevance': sm.get('avg_answer_relevance'),
            'avg_latency_ms': sm.get('avg_latency_ms'),
            'p95_latency_ms': sm.get('p95_latency_ms'),
            'error_rate': sm.get('error_rate'),
        })

    all_fail_cats = (
        db.query(FailureRecord.category, func.count(FailureRecord.id))
        .filter(FailureRecord.user_id == user['id'])
        .group_by(FailureRecord.category)
        .all()
    )
    failure_breakdown = [
        {'category': cat.replace('_', ' '), 'count': cnt}
        for cat, cnt in all_fail_cats
    ]

    return {
        'total_rag_systems': total_systems,
        'total_datasets': total_datasets,
        'total_benchmark_runs': len(bench_runs),
        'total_questions_tested': total_questions_tested,
        'avg_correctness': avg_correctness,
        'avg_latency_ms': avg_latency_ms,
        # Preserved legacy keys
        'total_documents': total_docs,
        'total_chunks': total_chunks,
        'evaluation_runs': legacy_runs_count + len(bench_runs),
        'average_latency_ms': avg_latency_ms,
        'recent_runs': recent_runs,
        'latest_failures': latest_failures,
        'failure_breakdown': failure_breakdown,
        'system_comparison_overview': system_overview,
    }
