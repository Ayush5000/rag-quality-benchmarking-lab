import json
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user
from app.models import BenchmarkRun, Dataset, QuestionResult, RagSystem
from app.schemas import BenchmarkCompareCreate, BenchmarkRunCreate
from app.services.benchmark_runner import build_source_verification, execute_benchmark_run
from app.services.security import enforce_rate_limit

router = APIRouter(prefix='/benchmarks', tags=['Benchmarks & Comparison'])


def _loads(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _serialize_run(run: BenchmarkRun) -> dict:
    return {
        'id': run.id,
        'rag_system_id': run.rag_system_id,
        'dataset_id': run.dataset_id,
        'system_name': run.system_name_snapshot,
        'dataset_name': run.dataset_name_snapshot,
        'status': run.status,
        'total_questions': run.total_questions,
        'completed_questions': run.completed_questions,
        'failed_questions': run.failed_questions,
        'summary_metrics': _loads(run.summary_metrics_json, {}),
        'llm_judge_used': run.llm_judge_used,
        'started_at': run.started_at.isoformat() if run.started_at else None,
        'completed_at': run.completed_at.isoformat() if run.completed_at else None,
        'created_at': run.created_at.isoformat() if run.created_at else None,
    }


def _serialize_question_result(r: QuestionResult) -> dict:
    contexts = _loads(r.retrieved_contexts_json, [])
    citations = _loads(r.citations_json, [])
    metrics = _loads(r.metrics_json, {})
    if 'source_verification' not in metrics:
        metrics['source_verification'] = build_source_verification(contexts, citations)
    return {
        'id': r.id,
        'benchmark_run_id': r.benchmark_run_id,
        'dataset_question_id': r.dataset_question_id,
        'question': r.question,
        'expected_answer': r.expected_answer,
        'actual_answer': r.actual_answer,
        'retrieved_contexts': contexts,
        'citations': citations,
        'reference_contexts': _loads(r.reference_contexts_json, []),
        'relevant_doc_ids': _loads(r.relevant_doc_ids_json, []),
        'relevant_chunk_ids': _loads(r.relevant_chunk_ids_json, []),
        'latency_ms': r.latency_ms,
        'http_status': r.http_status,
        'success': r.success,
        'error_type': r.error_type,
        'error_message': r.error_message,
        'token_usage': _loads(r.token_usage_json, None),
        'estimated_cost_usd': r.estimated_cost_usd,
        'metrics': metrics,
        'failure_categories': _loads(r.failure_categories_json, []),
        'failures': _loads(r.failure_reasons_json, []),
    }


@router.get('')
def list_benchmarks(
    dataset_id: int | None = None,
    rag_system_id: int | None = None,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    q = db.query(BenchmarkRun).filter(BenchmarkRun.user_id == user['id'])
    if dataset_id is not None:
        q = q.filter(BenchmarkRun.dataset_id == dataset_id)
    if rag_system_id is not None:
        q = q.filter(BenchmarkRun.rag_system_id == rag_system_id)
    rows = q.order_by(BenchmarkRun.id.desc()).all()
    return {'total_runs': len(rows), 'runs': [_serialize_run(r) for r in rows]}


@router.post('/run', status_code=201)
def run_benchmark(payload: BenchmarkRunCreate, user=Depends(current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(f'bench_run:{user["id"]}', max_attempts=25, window_seconds=300)
    rag_sys = db.query(RagSystem).filter(RagSystem.id == payload.rag_system_id, RagSystem.user_id == user['id']).first()
    if not rag_sys:
        raise HTTPException(404, 'RAG system not found.')
    dataset = db.query(Dataset).filter(Dataset.id == payload.dataset_id, Dataset.user_id == user['id']).first()
    if not dataset:
        raise HTTPException(404, 'Dataset not found.')

    try:
        run = execute_benchmark_run(
            db,
            user_id=user['id'],
            rag_system=rag_sys,
            dataset=dataset,
            top_k=payload.top_k,
            use_llm_judge=payload.use_llm_judge,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    results = (
        db.query(QuestionResult)
        .filter(QuestionResult.benchmark_run_id == run.id)
        .order_by(QuestionResult.id.asc())
        .all()
    )
    return {
        'run': _serialize_run(run),
        'results': [_serialize_question_result(r) for r in results],
        'methodology': _loads(run.methodology_json, {}),
    }


@router.post('/compare', status_code=201)
def run_comparison(payload: BenchmarkCompareCreate, user=Depends(current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(f'bench_cmp:{user["id"]}', max_attempts=15, window_seconds=300)
    dataset = db.query(Dataset).filter(Dataset.id == payload.dataset_id, Dataset.user_id == user['id']).first()
    if not dataset:
        raise HTTPException(404, 'Dataset not found.')

    unique_ids = list(dict.fromkeys(payload.rag_system_ids))
    if len(unique_ids) < 2:
        raise HTTPException(422, 'Select at least two distinct RAG systems to compare.')

    systems = (
        db.query(RagSystem)
        .filter(RagSystem.user_id == user['id'], RagSystem.id.in_(unique_ids))
        .all()
    )
    if len(systems) != len(unique_ids):
        raise HTTPException(404, 'One or more selected RAG systems were not found.')

    sys_map = {s.id: s for s in systems}
    runs = []
    for sid in unique_ids:
        try:
            run = execute_benchmark_run(
                db,
                user_id=user['id'],
                rag_system=sys_map[sid],
                dataset=dataset,
                top_k=payload.top_k,
                use_llm_judge=payload.use_llm_judge,
            )
            runs.append(_serialize_run(run))
        except ValueError as exc:
            raise HTTPException(422, str(exc))

    return {'dataset_id': dataset.id, 'dataset_name': dataset.name, 'runs': runs}


@router.get('/comparison')
def get_comparison(
    dataset_id: int | None = None,
    run_ids: str | None = Query(default=None),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    q = db.query(BenchmarkRun).filter(BenchmarkRun.user_id == user['id'])
    if run_ids:
        try:
            parsed_ids = [int(x.strip()) for x in run_ids.split(',') if x.strip()]
        except ValueError:
            raise HTTPException(422, 'run_ids must be comma-separated integers.')
        if parsed_ids:
            q = q.filter(BenchmarkRun.id.in_(parsed_ids))
    elif dataset_id is not None:
        q = q.filter(BenchmarkRun.dataset_id == dataset_id)

    rows = q.order_by(BenchmarkRun.id.desc()).all()

    # If filtering by dataset_id without explicit run_ids, pick the latest run per system for clean comparison
    if dataset_id is not None and not run_ids:
        seen_sys: set[int | str] = set()
        latest_per_system = []
        for r in rows:
            key = r.rag_system_id if r.rag_system_id is not None else r.system_name_snapshot
            if key not in seen_sys:
                seen_sys.add(key)
                latest_per_system.append(r)
        rows = latest_per_system

    return {'runs': [_serialize_run(r) for r in rows]}


@router.get('/{run_id}')
def get_benchmark_detail(run_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    run = db.query(BenchmarkRun).filter(BenchmarkRun.id == run_id, BenchmarkRun.user_id == user['id']).first()
    if not run:
        raise HTTPException(404, 'Benchmark run not found.')
    results = (
        db.query(QuestionResult)
        .filter(QuestionResult.benchmark_run_id == run.id)
        .order_by(QuestionResult.id.asc())
        .all()
    )
    return {
        'run': _serialize_run(run),
        'results': [_serialize_question_result(r) for r in results],
        'methodology': _loads(run.methodology_json, {}),
    }


@router.delete('/{run_id}')
def delete_benchmark_run(run_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    run = db.query(BenchmarkRun).filter(BenchmarkRun.id == run_id, BenchmarkRun.user_id == user['id']).first()
    if not run:
        raise HTTPException(404, 'Benchmark run not found.')
    db.delete(run)
    return {'status': 'deleted', 'id': run_id}
