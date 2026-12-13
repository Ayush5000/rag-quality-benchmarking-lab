import json
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.dependencies import current_user
from app.models import Dataset, DatasetQuestion
from app.schemas import DatasetCreateRequest, DatasetQuestionPayload
from app.services.dataset_importer import parse_csv_dataset, parse_json_dataset
from app.services.security import sanitize_filename, validate_upload_extension

router = APIRouter(prefix='/datasets', tags=['Datasets'])


def _serialize_question(q: DatasetQuestion) -> dict:
    return {
        'id': q.id,
        'dataset_id': q.dataset_id,
        'question': q.question,
        'expected_answer': q.expected_answer,
        'reference_contexts': json.loads(q.reference_contexts_json) if q.reference_contexts_json else [],
        'relevant_doc_ids': json.loads(q.relevant_doc_ids_json) if q.relevant_doc_ids_json else [],
        'relevant_chunk_ids': json.loads(q.relevant_chunk_ids_json) if q.relevant_chunk_ids_json else [],
        'row_index': q.row_index,
        'created_at': q.created_at.isoformat() if q.created_at else None,
    }


def _serialize_dataset(ds: Dataset, question_count: int) -> dict:
    return {
        'id': ds.id,
        'name': ds.name,
        'description': ds.description,
        'source_type': ds.source_type,
        'question_count': question_count,
        'created_at': ds.created_at.isoformat() if ds.created_at else None,
        'updated_at': ds.updated_at.isoformat() if ds.updated_at else None,
    }


@router.get('')
def list_datasets(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Dataset, func.count(DatasetQuestion.id))
        .outerjoin(DatasetQuestion, DatasetQuestion.dataset_id == Dataset.id)
        .filter(Dataset.user_id == user['id'])
        .group_by(Dataset.id)
        .order_by(Dataset.id.desc())
        .all()
    )
    return {'total_datasets': len(rows), 'datasets': [_serialize_dataset(ds, cnt) for ds, cnt in rows]}


@router.post('', status_code=201)
def create_dataset(payload: DatasetCreateRequest, user=Depends(current_user), db: Session = Depends(get_db)):
    ds = Dataset(
        user_id=user['id'],
        name=payload.name.strip(),
        description=(payload.description or '').strip() or None,
        source_type='manual',
    )
    db.add(ds)
    db.flush()
    return {'dataset': _serialize_dataset(ds, 0)}


@router.get('/{dataset_id}')
def get_dataset(dataset_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.user_id == user['id']).first()
    if not ds:
        raise HTTPException(404, 'Dataset not found.')
    questions = (
        db.query(DatasetQuestion)
        .filter(DatasetQuestion.dataset_id == ds.id)
        .order_by(DatasetQuestion.row_index, DatasetQuestion.id)
        .all()
    )
    return {
        'dataset': _serialize_dataset(ds, len(questions)),
        'questions': [_serialize_question(q) for q in questions],
    }


@router.delete('/{dataset_id}')
def delete_dataset(dataset_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.user_id == user['id']).first()
    if not ds:
        raise HTTPException(404, 'Dataset not found.')
    db.delete(ds)
    return {'status': 'deleted', 'id': dataset_id}


@router.post('/{dataset_id}/questions', status_code=201)
def add_question(
    dataset_id: int,
    payload: DatasetQuestionPayload,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.user_id == user['id']).first()
    if not ds:
        raise HTTPException(404, 'Dataset not found.')
    max_idx = (
        db.query(func.coalesce(func.max(DatasetQuestion.row_index), 0))
        .filter(DatasetQuestion.dataset_id == ds.id)
        .scalar()
    )
    q = DatasetQuestion(
        dataset_id=ds.id,
        question=payload.question,
        expected_answer=(payload.expected_answer or '').strip() or None,
        reference_contexts_json=json.dumps(payload.reference_contexts),
        relevant_doc_ids_json=json.dumps(payload.relevant_doc_ids),
        relevant_chunk_ids_json=json.dumps(payload.relevant_chunk_ids),
        row_index=int(max_idx) + 1,
    )
    db.add(q)
    db.flush()
    return {'question': _serialize_question(q)}


@router.delete('/{dataset_id}/questions/{question_id}')
def delete_question(dataset_id: int, question_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.user_id == user['id']).first()
    if not ds:
        raise HTTPException(404, 'Dataset not found.')
    q = (
        db.query(DatasetQuestion)
        .filter(DatasetQuestion.id == question_id, DatasetQuestion.dataset_id == ds.id)
        .first()
    )
    if not q:
        raise HTTPException(404, 'Question not found.')
    db.delete(q)
    return {'status': 'deleted', 'id': question_id}


@router.post('/import', status_code=201)
async def import_dataset(
    file: UploadFile = File(...),
    name: str = Form(...),
    description: str | None = Form(default=None),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    cleaned_name = name.strip()
    if len(cleaned_name) < 2:
        raise HTTPException(422, 'Dataset name must be at least 2 characters.')
    filename = sanitize_filename(file.filename)
    ext = validate_upload_extension(filename, {'.csv', '.json'})
    content = await file.read(config.MAX_DATASET_BYTES + 1)
    await file.close()

    if not content:
        raise HTTPException(400, 'Uploaded dataset file is empty.')
    if len(content) > config.MAX_DATASET_BYTES:
        raise HTTPException(413, f'Dataset file must be under {config.MAX_DATASET_BYTES // (1024 * 1024)} MB.')

    try:
        if ext == '.json':
            valid_rows, row_errors = parse_json_dataset(content)
            source_type = 'json'
        else:
            valid_rows, row_errors = parse_csv_dataset(content)
            source_type = 'csv'
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    if not valid_rows:
        raise HTTPException(
            422,
            {
                'message': 'No valid rows found in dataset file.',
                'errors': row_errors,
            },
        )

    ds = Dataset(
        user_id=user['id'],
        name=cleaned_name,
        description=(description or '').strip() or None,
        source_type=source_type,
    )
    db.add(ds)
    db.flush()

    for r in valid_rows:
        db.add(
            DatasetQuestion(
                dataset_id=ds.id,
                question=r['question'],
                expected_answer=r['expected_answer'],
                reference_contexts_json=json.dumps(r['reference_contexts']),
                relevant_doc_ids_json=json.dumps(r['relevant_doc_ids']),
                relevant_chunk_ids_json=json.dumps(r['relevant_chunk_ids']),
                metadata_json=json.dumps(r['metadata']),
                row_index=r['row_index'],
            )
        )
    db.flush()
    return {
        'dataset': _serialize_dataset(ds, len(valid_rows)),
        'imported_count': len(valid_rows),
        'rejected_count': len(row_errors),
        'row_errors': row_errors,
    }


@router.post('/load-sample', status_code=201)
def load_sample_dataset(user=Depends(current_user), db: Session = Depends(get_db)):
    sample_path = Path(__file__).resolve().parents[3] / 'docs' / 'sample_datasets' / 'ecommerce_rag_benchmark.json'
    if not sample_path.exists():
        raise HTTPException(404, 'Sample dataset file not found on server.')
    payload = json.loads(sample_path.read_text(encoding='utf-8'))
    questions = payload.get('questions') or []
    ds = Dataset(
        user_id=user['id'],
        name=payload.get('name', 'ShopEase Complete E-Commerce Benchmark (10 Qs)'),
        description=payload.get('description'),
        source_type='json',
    )
    db.add(ds)
    db.flush()
    for idx, q in enumerate(questions, start=1):
        db.add(
            DatasetQuestion(
                dataset_id=ds.id,
                question=q['question'],
                expected_answer=q.get('expected_answer'),
                reference_contexts_json=json.dumps(q.get('reference_contexts', [])),
                relevant_doc_ids_json=json.dumps(q.get('relevant_doc_ids', [])),
                relevant_chunk_ids_json=json.dumps(q.get('relevant_chunk_ids', [])),
                row_index=idx,
            )
        )
    db.flush()
    return {'dataset': _serialize_dataset(ds, len(questions)), 'imported_count': len(questions)}
