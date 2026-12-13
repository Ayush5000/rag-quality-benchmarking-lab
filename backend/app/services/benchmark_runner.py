import json
import time
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models import (
    BenchmarkRun,
    Chunk,
    Dataset,
    DatasetQuestion,
    Document,
    FailureRecord,
    QuestionResult,
    RagSystem,
    UserSetting,
)
from app.services.evaluator import (
    METRIC_METHODOLOGY,
    aggregate_benchmark_metrics,
    classify_failures,
    evaluate_answer_quality,
    evaluate_retrieval_ir,
)
from app.services.external_connector import invoke_external_rag
from app.services.llm_judge import evaluate_with_llm_judge
from app.services.rag_engine import generate_answer
from app.services.security import decrypt_secret_str


def _loads_list(raw: str | None) -> list:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except Exception:
        return []


def run_builtin_rag(
    db: Session,
    user_id: int,
    query: str,
    top_k: int = 3,
    filename: str | None = None,
    technique: str = 'tfidf_cosine',
) -> dict:
    q = (
        db.query(Chunk, Document.display_name)
        .join(Document, Document.id == Chunk.document_id)
        .filter(Document.user_id == user_id)
    )
    if filename:
        q = q.filter(Document.display_name == filename)
    rows = q.order_by(Document.id, Chunk.chunk_index).all()
    chunks = [
        {
            'filename': disp_name,
            'chunk_id': chunk.chunk_index,
            'page_number': chunk.page_number,
            'text': chunk.text,
            'word_count': chunk.word_count,
        }
        for chunk, disp_name in rows
    ]
    start = time.perf_counter()
    res = generate_answer(query, chunks, top_k=top_k, technique=technique)
    latency = round((time.perf_counter() - start) * 1000, 2)
    return {
        'success': True,
        'error_type': None,
        'error_message': None,
        'http_status': 200,
        'latency_ms': latency,
        'answer': res['answer'],
        'contexts': res['retrieved_context'],
        'sources': res['citations'],
        'session_id': None,
        'token_usage': None,
        'estimated_cost_usd': None,
        'raw_response_preview': None,
    }


def build_source_verification(retrieved_items: list[dict], citations: list[dict]) -> dict:
    verified_sources = []
    page_numbers: list[int] = []
    doc_names: list[str] = []

    for idx, ctx in enumerate(retrieved_items):
        cite = citations[idx] if idx < len(citations) and isinstance(citations[idx], dict) else {}
        pg = ctx.get('page_number') if ctx.get('page_number') is not None else cite.get('page_number')
        fname = ctx.get('filename') or cite.get('filename') or cite.get('source') or ctx.get('doc_id') or 'Uploaded Document'
        chunk_id = ctx.get('chunk_id') if ctx.get('chunk_id') is not None else cite.get('chunk_id')
        excerpt = (ctx.get('text') or '').strip()
        if len(excerpt) > 260:
            excerpt = excerpt[:257].rstrip() + '...'
        if pg is not None and int(pg) not in page_numbers:
            page_numbers.append(int(pg))
        if fname and fname not in doc_names:
            doc_names.append(str(fname))
        verified_sources.append({
            'rank': idx + 1,
            'filename': str(fname),
            'page_number': int(pg) if pg is not None else None,
            'chunk_id': chunk_id,
            'relevance_score': ctx.get('relevance_score') or cite.get('relevance_score'),
            'excerpt': excerpt,
        })

    if page_numbers:
        pages_label = ', '.join(f'Page {p}' for p in page_numbers)
        docs_label = ', '.join(doc_names)
        msg = (
            f'Doubt this result? Open {docs_label} and check {pages_label} to match and verify the answer word-for-word.'
        )
    elif verified_sources:
        msg = (
            'Doubt this result? Check and match the answer against the Retrieved Context snippet(s) and Chunk IDs below.'
        )
    else:
        msg = 'Source page verification is unavailable because no retrieved contexts or citations were exposed.'

    return {
        'available': bool(verified_sources),
        'page_numbers': page_numbers,
        'verified_sources': verified_sources,
        'message': msg,
    }


def execute_benchmark_run(
    db: Session,
    *,
    user_id: int,
    rag_system: RagSystem,
    dataset: Dataset,
    top_k: int | None = None,
    use_llm_judge: bool = False,
    http_client=None,
) -> BenchmarkRun:
    questions = (
        db.query(DatasetQuestion)
        .filter(DatasetQuestion.dataset_id == dataset.id)
        .order_by(DatasetQuestion.row_index, DatasetQuestion.id)
        .all()
    )
    if not questions:
        raise ValueError('Dataset has no questions to benchmark.')

    user_setting = db.query(UserSetting).filter(UserSetting.user_id == user_id).first()
    thresholds = {
        'correctness_threshold': user_setting.correctness_threshold if user_setting else 0.60,
        'faithfulness_threshold': user_setting.faithfulness_threshold if user_setting else 0.55,
        'relevance_threshold': user_setting.relevance_threshold if user_setting else 0.45,
    }

    judge_cfg = None
    if use_llm_judge and user_setting and user_setting.llm_judge_enabled:
        api_key = decrypt_secret_str(user_setting.llm_judge_api_key_enc)
        if user_setting.llm_judge_base_url and user_setting.llm_judge_model and api_key:
            judge_cfg = {
                'base_url': user_setting.llm_judge_base_url,
                'model': user_setting.llm_judge_model,
                'api_key': api_key,
            }

    run = BenchmarkRun(
        user_id=user_id,
        rag_system_id=rag_system.id,
        dataset_id=dataset.id,
        system_name_snapshot=rag_system.name,
        dataset_name_snapshot=dataset.name,
        status='running',
        total_questions=len(questions),
        completed_questions=0,
        failed_questions=0,
        llm_judge_used=bool(judge_cfg),
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.flush()

    effective_top_k = top_k or rag_system.top_k_default or 3
    result_dicts: list[dict] = []
    any_success = False
    any_error = False

    for q_row in questions:
        ref_contexts = _loads_list(q_row.reference_contexts_json)
        rel_docs = _loads_list(q_row.relevant_doc_ids_json)
        rel_chunks = _loads_list(q_row.relevant_chunk_ids_json)

        if rag_system.system_type == 'builtin_local':
            invocation = run_builtin_rag(
                db,
                user_id,
                q_row.question,
                top_k=effective_top_k,
                technique=rag_system.retrieval_technique or 'tfidf_cosine',
            )
        else:
            invocation = invoke_external_rag(
                rag_system,
                q_row.question,
                top_k=effective_top_k,
                http_client=http_client,
            )

        retrieved_items = invocation.get('contexts') or []
        retrieved_texts = [item['text'] for item in retrieved_items if item.get('text')]
        citations = invocation.get('sources') or []

        if invocation['success']:
            any_success = True
            ans_metrics = evaluate_answer_quality(
                question=q_row.question,
                actual_answer=invocation['answer'] or '',
                expected_answer=q_row.expected_answer,
                retrieved_contexts=retrieved_texts,
                reference_contexts=ref_contexts,
            )
            ret_metrics = evaluate_retrieval_ir(
                retrieved_items=retrieved_items,
                relevant_chunk_ids=rel_chunks,
                relevant_doc_ids=rel_docs,
                reference_contexts=ref_contexts,
                citations=citations,
                top_k=effective_top_k,
            )
            llm_judge_res = None
            if judge_cfg:
                llm_judge_res = evaluate_with_llm_judge(
                    base_url=judge_cfg['base_url'],
                    api_key=judge_cfg['api_key'],
                    model=judge_cfg['model'],
                    question=q_row.question,
                    actual_answer=invocation['answer'] or '',
                    expected_answer=q_row.expected_answer,
                    retrieved_contexts=retrieved_texts,
                )
            combined_metrics = {
                **ans_metrics,
                'retrieval': ret_metrics,
                'llm_judge': llm_judge_res,
                'source_verification': build_source_verification(retrieved_items, citations),
            }
        else:
            any_error = True
            ans_metrics = {}
            ret_metrics = {'available': False, 'status': 'Unavailable due to API error'}
            combined_metrics = {'retrieval': ret_metrics}

        # Cost fallback to user default pricing if system pricing unset
        est_cost = invocation.get('estimated_cost_usd')
        if est_cost is None and invocation.get('token_usage') and user_setting:
            if user_setting.input_cost_per_1k is not None or user_setting.output_cost_per_1k is not None:
                tu = invocation['token_usage']
                in_r = float(user_setting.input_cost_per_1k or 0.0)
                out_r = float(user_setting.output_cost_per_1k or 0.0)
                est_cost = round((tu.get('prompt_tokens', 0) / 1000.0) * in_r + (tu.get('completion_tokens', 0) / 1000.0) * out_r, 6)

        failures = classify_failures(
            success=invocation['success'],
            error_type=invocation.get('error_type'),
            error_message=invocation.get('error_message'),
            actual_answer=invocation.get('answer'),
            expected_answer=q_row.expected_answer,
            retrieved_items=retrieved_items,
            citations=citations,
            relevant_doc_ids=rel_docs,
            relevant_chunk_ids=rel_chunks,
            answer_metrics=ans_metrics,
            retrieval_metrics=ret_metrics,
            thresholds=thresholds,
        )

        q_res = QuestionResult(
            benchmark_run_id=run.id,
            dataset_question_id=q_row.id,
            question=q_row.question,
            expected_answer=q_row.expected_answer,
            actual_answer=invocation.get('answer'),
            retrieved_contexts_json=json.dumps(retrieved_items),
            citations_json=json.dumps(citations),
            reference_contexts_json=json.dumps(ref_contexts),
            relevant_doc_ids_json=json.dumps(rel_docs),
            relevant_chunk_ids_json=json.dumps(rel_chunks),
            latency_ms=invocation.get('latency_ms'),
            http_status=invocation.get('http_status'),
            success=bool(invocation['success']),
            error_type=invocation.get('error_type'),
            error_message=invocation.get('error_message'),
            token_usage_json=json.dumps(invocation.get('token_usage')) if invocation.get('token_usage') else None,
            estimated_cost_usd=est_cost,
            metrics_json=json.dumps(combined_metrics),
            failure_categories_json=json.dumps([f['category'] for f in failures]),
            failure_reasons_json=json.dumps(failures),
        )
        db.add(q_res)
        db.flush()

        for f in failures:
            db.add(
                FailureRecord(
                    user_id=user_id,
                    benchmark_run_id=run.id,
                    question_result_id=q_res.id,
                    rag_system_id=rag_system.id,
                    category=f['category'],
                    severity=f['severity'],
                    classification_method=f['classification_method'],
                    reason=f['reason'],
                    evidence_json=json.dumps(f.get('evidence') or {}),
                )
            )

        run.completed_questions += 1
        if failures:
            run.failed_questions += 1

        result_dicts.append({
            'success': invocation['success'],
            'latency_ms': invocation.get('latency_ms'),
            'token_usage': invocation.get('token_usage'),
            'estimated_cost_usd': est_cost,
            'metrics': combined_metrics,
        })

    summary = aggregate_benchmark_metrics(result_dicts)
    run.summary_metrics_json = json.dumps(summary)
    run.methodology_json = json.dumps(METRIC_METHODOLOGY)
    run.completed_at = datetime.now(timezone.utc)
    if not any_success:
        run.status = 'failed'
    elif any_error:
        run.status = 'partial'
    else:
        run.status = 'completed'
    db.flush()
    return run
