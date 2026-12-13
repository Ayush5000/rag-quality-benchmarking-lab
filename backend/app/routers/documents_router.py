import json
import secrets
import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.dependencies import current_user
from app.models import Chunk, Document, EvaluationRun
from app.schemas import EvaluationRequest, QueryRequest
from app.services.chunking import split_into_chunks, split_into_chunks_with_pages
from app.services.document_processor import extract_pages, extract_text
from app.services.evaluator import evaluate_answer_quality, evaluate_faithfulness, evaluate_retrieval
from app.services.rag_engine import generate_answer
from app.services.retrieval import retrieve_chunks
from app.services.security import sanitize_filename, validate_upload_extension

router = APIRouter(tags=['Documents & Legacy Local RAG'])


def _user_chunks(db: Session, user_id: int, filename: str | None = None) -> list[dict]:
    q = (
        db.query(Chunk, Document.display_name)
        .join(Document, Document.id == Chunk.document_id)
        .filter(Document.user_id == user_id)
    )
    if filename:
        q = q.filter(Document.display_name == filename)
    rows = q.order_by(Document.id, Chunk.chunk_index).all()
    return [
        {
            'filename': disp,
            'chunk_id': c.chunk_index,
            'page_number': c.page_number,
            'text': c.text,
            'word_count': c.word_count,
        }
        for c, disp in rows
    ]


@router.post('/documents/extract')
async def upload_document(
    file: UploadFile = File(...),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    filename = sanitize_filename(file.filename)
    ext = validate_upload_extension(filename, {'.pdf', '.txt'})
    content = await file.read(config.MAX_UPLOAD_BYTES + 1)
    await file.close()
    if not content:
        raise HTTPException(400, 'The selected file is empty.')
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, f'File size must be under {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB.')
    if ext == '.pdf' and not content.startswith(b'%PDF-'):
        raise HTTPException(400, 'The file does not appear to be a valid PDF.')
    if ext == '.txt' and b'\x00' in content:
        raise HTTPException(400, 'The TXT file contains binary data.')

    try:
        pages = extract_pages(content, filename)
        extracted = '\n'.join(p['text'] for p in pages)
        if len(extracted) > 5_000_000:
            raise ValueError('Extracted text is too large to index (5 MB limit).')
        chunks = split_into_chunks_with_pages(pages, 100, 15)
        existing = (
            db.query(Document)
            .filter(Document.display_name == filename, Document.user_id == user['id'])
            .first()
        )
        if existing:
            db.delete(existing)
            db.flush()

        storage_key = f'user-{user["id"]}-{secrets.token_hex(8)}-{filename}'
        doc = Document(
            filename=storage_key,
            display_name=filename,
            characters_extracted=len(extracted),
            total_chunks=len(chunks),
            user_id=user['id'],
        )
        db.add(doc)
        db.flush()

        for c in chunks:
            db.add(
                Chunk(
                    document_id=doc.id,
                    chunk_index=c['chunk_id'],
                    page_number=c.get('page_number'),
                    text=c['text'],
                    word_count=c['word_count'],
                )
            )
        db.flush()
        return {
            'id': doc.id,
            'filename': filename,
            'status': 'success',
            'characters_extracted': len(extracted),
            'total_chunks': len(chunks),
        }
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get('/documents')
def list_documents(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Document)
        .filter(Document.user_id == user['id'])
        .order_by(Document.id.desc())
        .all()
    )
    docs = [
        {
            'id': r.id,
            'filename': r.display_name or r.filename,
            'characters_extracted': r.characters_extracted,
            'total_chunks': r.total_chunks,
            'created_at': r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    return {'total_documents': len(docs), 'documents': docs}


@router.get('/documents/{document_id}/chunks')
def get_document_chunks(document_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id, Document.user_id == user['id']).first()
    if not doc:
        raise HTTPException(404, 'Document not found.')
    chunks = (
        db.query(Chunk)
        .filter(Chunk.document_id == doc.id)
        .order_by(Chunk.chunk_index)
        .all()
    )
    return {
        'document_id': doc.id,
        'filename': doc.display_name or doc.filename,
        'chunks': [
            {
                'id': c.id,
                'chunk_index': c.chunk_index,
                'page_number': c.page_number,
                'word_count': c.word_count,
                'text': c.text,
            }
            for c in chunks
        ],
    }


@router.delete('/documents/{document_id}')
def delete_document(document_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id, Document.user_id == user['id']).first()
    if not doc:
        raise HTTPException(404, 'Document not found.')
    db.delete(doc)
    return {'status': 'deleted', 'id': document_id}


@router.post('/documents/load-samples', status_code=201)
def load_sample_documents(user=Depends(current_user), db: Session = Depends(get_db)):
    docs_base = Path(__file__).resolve().parents[3] / 'docs'
    docs_dir = docs_base / 'sample_documents'
    policies_dir = docs_base / 'sample_policies'
    candidates: list[tuple[Path, bool]] = []
    if policies_dir.exists():
        for pdf_path in sorted(policies_dir.glob('*.pdf')):
            candidates.append((pdf_path, True))
    if docs_dir.exists():
        for txt_path in sorted(docs_dir.glob('*.txt')):
            candidates.append((txt_path, False))
    if not candidates:
        raise HTTPException(404, 'Sample documents folder not found on server.')

    loaded = []
    for file_path, is_pdf in candidates:
        if is_pdf:
            pages = extract_pages(file_path.read_bytes(), file_path.name)
            content = '\n'.join(p['text'] for p in pages)
            chunks = split_into_chunks_with_pages(pages, 100, 15)
        else:
            content = file_path.read_text(encoding='utf-8').strip()
            if not content:
                continue
            chunks = split_into_chunks(content, 100, 15)

        existing = (
            db.query(Document)
            .filter(Document.display_name == file_path.name, Document.user_id == user['id'])
            .first()
        )
        if existing:
            db.delete(existing)
            db.flush()
        doc = Document(
            filename=f'user-{user["id"]}-{secrets.token_hex(8)}-{file_path.name}',
            display_name=file_path.name,
            characters_extracted=len(content),
            total_chunks=len(chunks),
            user_id=user['id'],
        )
        db.add(doc)
        db.flush()
        for c in chunks:
            db.add(
                Chunk(
                    document_id=doc.id,
                    chunk_index=c['chunk_id'],
                    page_number=c.get('page_number'),
                    text=c['text'],
                    word_count=c['word_count'],
                )
            )
        loaded.append({'id': doc.id, 'filename': file_path.name, 'total_chunks': len(chunks)})
    db.flush()
    return {'loaded_count': len(loaded), 'documents': loaded}


@router.post('/rag/query')
def rag_query(payload: QueryRequest, user=Depends(current_user), db: Session = Depends(get_db)):
    if payload.filename:
        found = (
            db.query(Document.id)
            .filter(Document.display_name == payload.filename, Document.user_id == user['id'])
            .first()
        )
        if not found:
            raise HTTPException(404, 'Document not found.')
    chunks = _user_chunks(db, user['id'], payload.filename)
    start = time.perf_counter()
    result = generate_answer(payload.query, chunks, payload.top_k)
    latency = round((time.perf_counter() - start) * 1000, 2)
    return {'system': 'Built-in Sample RAG', 'query': payload.query, **result, 'latency_ms': latency}


@router.post('/retrieve')
def retrieve(payload: QueryRequest, user=Depends(current_user), db: Session = Depends(get_db)):
    if payload.filename:
        found = (
            db.query(Document.id)
            .filter(Document.display_name == payload.filename, Document.user_id == user['id'])
            .first()
        )
        if not found:
            raise HTTPException(404, 'Document not found.')
    chunks = _user_chunks(db, user['id'], payload.filename)
    results = retrieve_chunks(payload.query, chunks, payload.top_k)
    return {'query': payload.query, 'total_results': len(results), 'results': results}


@router.post('/evaluate')
def evaluate(payload: EvaluationRequest, user=Depends(current_user), db: Session = Depends(get_db)):
    if payload.filename:
        found = (
            db.query(Document.id)
            .filter(Document.display_name == payload.filename, Document.user_id == user['id'])
            .first()
        )
        if not found:
            raise HTTPException(404, 'Document not found.')
    chunks = _user_chunks(db, user['id'], payload.filename)
    if payload.relevant_chunk_ids and not payload.filename:
        raise HTTPException(422, 'Select one document when providing ground-truth chunk IDs.')
    valid_ids = {c['chunk_id'] for c in chunks}
    if any(cid not in valid_ids for cid in payload.relevant_chunk_ids):
        raise HTTPException(422, 'A ground-truth chunk ID does not exist in the selected document.')

    start = time.perf_counter()
    rag = generate_answer(payload.query, chunks, payload.top_k)
    latency = round((time.perf_counter() - start) * 1000, 2)
    retrieved_ids = [item['chunk_id'] for item in rag['retrieved_context']]
    retrieved_texts = [item['text'] for item in rag['retrieved_context']]

    retrieval_metrics = (
        evaluate_retrieval(retrieved_ids, payload.relevant_chunk_ids)
        if payload.relevant_chunk_ids
        else {'precision': None, 'recall': None, 'f1': None, 'status': 'Ground-truth labels not provided'}
    )
    faithfulness = evaluate_faithfulness(rag['answer'], retrieved_texts)
    ans_quality = evaluate_answer_quality(
        question=payload.query,
        actual_answer=rag['answer'],
        expected_answer=payload.expected_answer,
        retrieved_contexts=retrieved_texts,
    )
    metrics = {
        'retrieval': retrieval_metrics,
        'faithfulness': faithfulness,
        'answer_correctness': ans_quality.get('answer_correctness'),
        'answer_relevance': ans_quality.get('answer_relevance'),
        'answer_available': bool(rag['answer']),
        'latency_ms': latency,
    }
    run = EvaluationRun(
        system_name='Built-in Sample RAG',
        query=payload.query,
        answer=rag['answer'],
        metrics_json=json.dumps(metrics),
        latency_ms=latency,
        user_id=user['id'],
        expected_answer=payload.expected_answer,
    )
    db.add(run)
    db.flush()
    return {
        'run_id': run.id,
        'query': payload.query,
        'answer': rag['answer'],
        'citations': rag['citations'],
        'metrics': metrics,
    }


@router.get('/experiments')
def experiments(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.user_id == user['id'])
        .order_by(EvaluationRun.id.desc())
        .all()
    )
    return {
        'total_runs': len(rows),
        'experiments': [
            {
                'id': r.id,
                'system_name': r.system_name,
                'query': r.query,
                'answer': r.answer,
                'latency_ms': r.latency_ms,
                'expected_answer': r.expected_answer,
                'created_at': r.created_at.isoformat() if r.created_at else None,
                'metrics': json.loads(r.metrics_json or '{}'),
            }
            for r in rows
        ],
    }
