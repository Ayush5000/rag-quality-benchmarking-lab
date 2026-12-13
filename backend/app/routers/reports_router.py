import json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user
from app.models import BenchmarkRun, Dataset, EvaluationRun, QuestionResult, RagSystem, Report
from app.services.report_generator import (
    build_benchmark_report_payload,
    generate_benchmark_csv,
    generate_benchmark_pdf,
)

router = APIRouter(prefix='/reports', tags=['Reports'])


def _get_benchmark_payload(run_id: int, user_id: int, db: Session) -> dict:
    run = db.query(BenchmarkRun).filter(BenchmarkRun.id == run_id, BenchmarkRun.user_id == user_id).first()
    if not run:
        raise HTTPException(404, 'Benchmark run not found.')
    results = (
        db.query(QuestionResult)
        .filter(QuestionResult.benchmark_run_id == run.id)
        .order_by(QuestionResult.id.asc())
        .all()
    )
    system = db.query(RagSystem).filter(RagSystem.id == run.rag_system_id).first() if run.rag_system_id else None
    dataset = db.query(Dataset).filter(Dataset.id == run.dataset_id).first() if run.dataset_id else None
    return build_benchmark_report_payload(run, results, system=system, dataset=dataset)


@router.get('')
def list_reports(user=Depends(current_user), db: Session = Depends(get_db)):
    bench_runs = (
        db.query(BenchmarkRun)
        .filter(BenchmarkRun.user_id == user['id'])
        .order_by(BenchmarkRun.id.desc())
        .all()
    )
    eval_runs = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.user_id == user['id'])
        .order_by(EvaluationRun.id.desc())
        .all()
    )
    saved = (
        db.query(Report)
        .filter(Report.user_id == user['id'])
        .order_by(Report.id.desc())
        .limit(50)
        .all()
    )
    return {
        'benchmark_runs': [
            {
                'id': r.id,
                'system_name': r.system_name_snapshot,
                'dataset_name': r.dataset_name_snapshot,
                'status': r.status,
                'total_questions': r.total_questions,
                'failed_questions': r.failed_questions,
                'created_at': r.created_at.isoformat() if r.created_at else None,
            }
            for r in bench_runs
        ],
        'legacy_evaluation_runs': [
            {
                'id': r.id,
                'system_name': r.system_name,
                'query': r.query,
                'latency_ms': r.latency_ms,
                'created_at': r.created_at.isoformat() if r.created_at else None,
            }
            for r in eval_runs
        ],
        'export_history': [
            {
                'id': rep.id,
                'title': rep.title,
                'format': rep.format,
                'benchmark_run_id': rep.benchmark_run_id,
                'created_at': rep.created_at.isoformat() if rep.created_at else None,
            }
            for rep in saved
        ],
    }


@router.get('/benchmark/{run_id}/json')
def export_benchmark_json(run_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    payload = _get_benchmark_payload(run_id, user['id'], db)
    db.add(
        Report(
            user_id=user['id'],
            benchmark_run_id=run_id,
            title=f"Benchmark #{run_id} ({payload['benchmark_run']['system_name']})",
            report_type='benchmark',
            format='json',
        )
    )
    content = json.dumps(payload, indent=2)
    return Response(
        content=content,
        media_type='application/json',
        headers={'Content-Disposition': f'attachment; filename="benchmark-report-{run_id}.json"'},
    )


@router.get('/benchmark/{run_id}/csv')
def export_benchmark_csv(run_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    payload = _get_benchmark_payload(run_id, user['id'], db)
    csv_text = generate_benchmark_csv(payload)
    db.add(
        Report(
            user_id=user['id'],
            benchmark_run_id=run_id,
            title=f"Benchmark #{run_id} ({payload['benchmark_run']['system_name']})",
            report_type='benchmark',
            format='csv',
        )
    )
    return Response(
        content=csv_text,
        media_type='text/csv',
        headers={'Content-Disposition': f'attachment; filename="benchmark-report-{run_id}.csv"'},
    )


@router.get('/benchmark/{run_id}/pdf')
def export_benchmark_pdf(run_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    payload = _get_benchmark_payload(run_id, user['id'], db)
    pdf_bytes = generate_benchmark_pdf(payload)
    db.add(
        Report(
            user_id=user['id'],
            benchmark_run_id=run_id,
            title=f"Benchmark #{run_id} ({payload['benchmark_run']['system_name']})",
            report_type='benchmark',
            format='pdf',
        )
    )
    return Response(
        content=pdf_bytes,
        media_type='application/pdf',
        headers={'Content-Disposition': f'attachment; filename="benchmark-report-{run_id}.pdf"'},
    )


@router.get('/{run_id}')
def legacy_report(run_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    row = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.id == run_id, EvaluationRun.user_id == user['id'])
        .first()
    )
    if not row:
        raise HTTPException(404, 'Experiment not found.')
    return JSONResponse({
        'id': row.id,
        'system_name': row.system_name,
        'query': row.query,
        'answer': row.answer,
        'latency_ms': row.latency_ms,
        'expected_answer': row.expected_answer,
        'created_at': row.created_at.isoformat() if row.created_at else None,
        'metrics': json.loads(row.metrics_json or '{}'),
    })
