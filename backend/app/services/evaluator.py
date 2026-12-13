import math
import re
import numpy as np

from app.services.embeddings import active_similarity_backend, compute_pairwise_max_similarity, compute_text_similarity

STOPWORDS = {
    'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
    'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'from', 'as',
    'and', 'or', 'but', 'if', 'then', 'than', 'that', 'this', 'these', 'those',
    'it', 'its', 'they', 'their', 'we', 'our', 'you', 'your', 'can', 'could',
    'will', 'would', 'should', 'may', 'might', 'do', 'does', 'did', 'have', 'has', 'had',
    'what', 'when', 'where', 'which', 'who', 'whom', 'how', 'why',
}

REFUSAL_PHRASES = (
    'i could not find relevant information',
    'i do not know',
    "i don't know",
    'no relevant information',
    'not mentioned in the context',
    'unable to answer',
    'cannot answer based on',
)

METRIC_METHODOLOGY = {
    'answer_correctness': {
        'type': 'deterministic_plus_similarity',
        'description': (
            'Weighted blend of semantic/TF-IDF similarity (0.55), stopword-filtered key-token F1 (0.30), '
            'and numeric/entity exact agreement (0.15) against expected_answer.'
        ),
        'requires': ['expected_answer', 'actual_answer'],
    },
    'semantic_similarity': {
        'type': 'deterministic_embedding_or_tfidf',
        'description': (
            'Cosine similarity between actual_answer and expected_answer using SentenceTransformer when enabled '
            'and available, otherwise deterministic word+char TF-IDF n-gram cosine similarity.'
        ),
        'requires': ['expected_answer', 'actual_answer'],
    },
    'answer_relevance': {
        'type': 'heuristic_similarity',
        'description': (
            'Heuristic measure of how directly actual_answer addresses the question (question-answer similarity, '
            'substantive length, and non-refusal check).'
        ),
        'requires': ['question', 'actual_answer'],
    },
    'completeness': {
        'type': 'heuristic_fact_recall',
        'description': (
            'Coverage of reference sentences/key tokens from expected_answer (or reference_contexts) within actual_answer.'
        ),
        'requires': ['expected_answer or reference_contexts', 'actual_answer'],
    },
    'context_relevance': {
        'type': 'heuristic_similarity',
        'description': (
            'Mean similarity between the question and each retrieved context returned by the RAG system.'
        ),
        'requires': ['question', 'retrieved_contexts'],
    },
    'faithfulness': {
        'type': 'heuristic_claim_grounding',
        'description': (
            'Sentence-level grounding heuristic checking whether each answer sentence and its numeric/proper tokens '
            'are supported by the retrieved contexts (not an NLI model or LLM judge unless LLM judge is enabled).'
        ),
        'requires': ['actual_answer', 'retrieved_contexts'],
    },
    'hallucination_risk': {
        'type': 'heuristic_claim_verification',
        'description': (
            'Flags unsupported sentences and numeric/percentage mismatches not present in retrieved contexts '
            '(or contradicting reference contexts/expected answer).'
        ),
        'requires': ['actual_answer', 'retrieved_contexts or reference_contexts or expected_answer'],
    },
    'retrieval_precision_at_k': {
        'type': 'deterministic_ir',
        'description': 'Exact Precision@K = |retrieved[:K] ∩ relevant| / K.',
        'requires': ['retrieved_contexts or retrieved_ids', 'relevant_doc_ids / relevant_chunk_ids / reference_contexts'],
    },
    'retrieval_recall_at_k': {
        'type': 'deterministic_ir',
        'description': 'Exact Recall@K = |retrieved[:K] ∩ relevant| / |relevant|.',
        'requires': ['retrieved_contexts or retrieved_ids', 'relevant_doc_ids / relevant_chunk_ids / reference_contexts'],
    },
    'retrieval_f1_at_k': {
        'type': 'deterministic_ir',
        'description': 'Harmonic mean of Precision@K and Recall@K.',
        'requires': ['retrieved_contexts or retrieved_ids', 'relevant_doc_ids / relevant_chunk_ids / reference_contexts'],
    },
    'mrr': {
        'type': 'deterministic_ir',
        'description': 'Reciprocal Rank = 1 / rank_of_first_relevant_item (averaged across questions for MRR).',
        'requires': ['retrieved_contexts or retrieved_ids', 'relevant_doc_ids / relevant_chunk_ids / reference_contexts'],
    },
    'map': {
        'type': 'deterministic_ir',
        'description': 'Average Precision = (1 / |relevant|) * sum(Precision@i * rel_i), averaged for MAP.',
        'requires': ['retrieved_contexts or retrieved_ids', 'relevant_doc_ids / relevant_chunk_ids / reference_contexts'],
    },
    'ndcg_at_k': {
        'type': 'deterministic_ir',
        'description': 'Normalized Discounted Cumulative Gain = DCG@K / IDCG@K using log2(rank + 1) discounting.',
        'requires': ['retrieved_contexts or retrieved_ids', 'relevant_doc_ids / relevant_chunk_ids / reference_contexts'],
    },
    'llm_judge': {
        'type': 'llm_judge_optional',
        'description': 'Optional OpenAI-compatible LLM-as-a-judge scoring stored separately from deterministic metrics.',
        'requires': ['configured LLM judge credentials'],
    },
}


def _tokenize_content(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", (text or '').lower())
    return [t for t in tokens if t not in STOPWORDS and len(t) > 1]


def _extract_numbers(text: str) -> set[str]:
    return set(re.findall(r'\b\d+(?:\.\d+)?%?\b', text or ''))


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r'(?<=[.!?])\s+|\n+', (text or '').strip())
    return [p.strip() for p in parts if len(p.strip()) >= 4]


def _token_f1(pred: str, gold: str) -> float:
    p_tokens = _tokenize_content(pred)
    g_tokens = _tokenize_content(gold)
    if not p_tokens or not g_tokens:
        return 0.0
    p_counts: dict[str, int] = {}
    for tok in p_tokens:
        p_counts[tok] = p_counts.get(tok, 0) + 1
    overlap = 0
    for tok in g_tokens:
        if p_counts.get(tok, 0) > 0:
            overlap += 1
            p_counts[tok] -= 1
    if overlap == 0:
        return 0.0
    prec = overlap / len(p_tokens)
    rec = overlap / len(g_tokens)
    return round((2 * prec * rec) / (prec + rec), 4)


def _is_refusal(answer: str) -> bool:
    low = (answer or '').strip().lower()
    return any(phrase in low for phrase in REFUSAL_PHRASES)


def evaluate_retrieval_ir(
    *,
    retrieved_items: list[dict],
    relevant_chunk_ids: list[int] | None = None,
    relevant_doc_ids: list[str] | None = None,
    reference_contexts: list[str] | None = None,
    citations: list[dict] | None = None,
    top_k: int | None = None,
) -> dict:
    """Compute mathematically exact Precision@K, Recall@K, F1@K, MRR (RR), AP, and NDCG@K.

    Returns None for all metrics if retrieved_items is empty OR no ground truth was provided.
    """
    relevant_chunks = [int(x) for x in (relevant_chunk_ids or [])]
    relevant_docs = [str(x).strip().lower() for x in (relevant_doc_ids or []) if str(x).strip()]
    ref_contexts = [str(x).strip() for x in (reference_contexts or []) if str(x).strip()]

    has_gt = bool(relevant_chunks or relevant_docs or ref_contexts)
    if not has_gt:
        return {
            'available': False,
            'precision_at_k': None,
            'recall_at_k': None,
            'f1_at_k': None,
            'mrr': None,
            'map': None,
            'ndcg_at_k': None,
            'k': 0,
            'matched_count': 0,
            'method': 'none',
            'status': 'Unavailable: no ground-truth IDs or reference contexts supplied.',
        }

    if not retrieved_items:
        return {
            'available': False,
            'precision_at_k': None,
            'recall_at_k': None,
            'f1_at_k': None,
            'mrr': None,
            'map': None,
            'ndcg_at_k': None,
            'k': 0,
            'matched_count': 0,
            'method': 'none',
            'status': 'Unavailable: RAG system did not return retrieved contexts.',
        }

    k = top_k if (top_k and top_k > 0) else len(retrieved_items)
    ranked = retrieved_items[:k]

    # Determine binary relevance vector and total relevant count R
    rel_flags: list[int] = []
    matched_gt_keys: set[str] = set()

    has_item_doc_ids = any(
        bool(item.get('doc_id') or item.get('filename') or item.get('source'))
        for item in ranked
    )
    has_item_chunk_ids = any(item.get('chunk_id') is not None for item in ranked)

    if relevant_chunks and has_item_chunk_ids:
        method = 'deterministic_chunk_id'
        gt_set = set(relevant_chunks)
        total_relevant = len(gt_set)
        seen_ids: set[int] = set()
        for item in ranked:
            cid = item.get('chunk_id')
            is_rel = cid is not None and int(cid) in gt_set and int(cid) not in seen_ids
            if is_rel:
                seen_ids.add(int(cid))
                matched_gt_keys.add(str(cid))
            rel_flags.append(1 if is_rel else 0)
    elif relevant_docs and (has_item_doc_ids or citations):
        method = 'deterministic_doc_id'
        gt_set = set(relevant_docs)
        total_relevant = len(gt_set)
        seen_docs: set[str] = set()
        doc_candidates = ranked if has_item_doc_ids else (citations or [])[:k]
        k = len(doc_candidates)
        ranked = doc_candidates
        for item in ranked:
            doc_key = str(item.get('doc_id') or item.get('filename') or item.get('source') or '').strip().lower()
            is_rel = bool(doc_key) and (doc_key in gt_set or any(g in doc_key for g in gt_set))
            if is_rel:
                matched = next((g for g in gt_set if g == doc_key or g in doc_key), doc_key)
                if matched in seen_docs:
                    is_rel = False
                else:
                    seen_docs.add(matched)
                    matched_gt_keys.add(matched)
            rel_flags.append(1 if is_rel else 0)
    elif ref_contexts:
        method = 'reference_context_similarity'
        total_relevant = len(ref_contexts)
        matched_ref_indices: set[int] = set()
        for item in ranked:
            ctx_text = str(item.get('text') or '').strip()
            is_rel = False
            if ctx_text:
                # Check exact containment first, then similarity threshold
                for r_idx, ref in enumerate(ref_contexts):
                    if r_idx in matched_ref_indices:
                        continue
                    if ref.lower() in ctx_text.lower() or ctx_text.lower() in ref.lower():
                        is_rel = True
                        matched_ref_indices.add(r_idx)
                        matched_gt_keys.add(str(r_idx))
                        break
                    sim, _ = compute_text_similarity(ctx_text, ref)
                    if sim >= 0.50:
                        is_rel = True
                        matched_ref_indices.add(r_idx)
                        matched_gt_keys.add(str(r_idx))
                        break
            rel_flags.append(1 if is_rel else 0)
    else:
        return {
            'available': False,
            'precision_at_k': None,
            'recall_at_k': None,
            'f1_at_k': None,
            'mrr': None,
            'map': None,
            'ndcg_at_k': None,
            'k': 0,
            'matched_count': 0,
            'method': 'none',
            'status': 'Unavailable: retrieved items lack document/chunk IDs and no reference contexts were supplied.',
        }

    k_actual = len(ranked)
    hits = sum(rel_flags)
    precision = hits / k_actual if k_actual else 0.0
    recall = len(matched_gt_keys) / total_relevant if total_relevant else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    # Reciprocal rank (1-indexed)
    rr = 0.0
    for idx, flag in enumerate(rel_flags, start=1):
        if flag == 1:
            rr = 1.0 / idx
            break

    # Average Precision (AP)
    running_hits = 0
    precision_sum = 0.0
    for idx, flag in enumerate(rel_flags, start=1):
        if flag == 1:
            running_hits += 1
            precision_sum += running_hits / idx
    ap = precision_sum / total_relevant if total_relevant else 0.0

    # NDCG@K
    dcg = sum(flag / math.log2(idx + 1) for idx, flag in enumerate(rel_flags, start=1))
    ideal_hits = min(k_actual, total_relevant)
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    ndcg = (dcg / idcg) if idcg > 0 else 0.0

    return {
        'available': True,
        'precision_at_k': round(precision, 4),
        'recall_at_k': round(recall, 4),
        'f1_at_k': round(f1, 4),
        'mrr': round(rr, 4),
        'map': round(ap, 4),
        'ndcg_at_k': round(ndcg, 4),
        'k': k_actual,
        'matched_count': len(matched_gt_keys),
        'total_relevant': total_relevant,
        'method': method,
        'status': 'Computed from retrieved items and ground truth.',
        'rank_breakdown': [
            {
                'rank': idx,
                'relevant': bool(flag),
                'label': str(
                    item.get('doc_id')
                    or item.get('filename')
                    or item.get('source')
                    or (f"Chunk #{item['chunk_id']}" if item.get('chunk_id') is not None else f'Item {idx}')
                ),
            }
            for idx, (item, flag) in enumerate(zip(ranked, rel_flags), start=1)
        ],
        'formula_summary': (
            f'Hits={hits}/{k_actual} (P@{k_actual}={precision:.2f}), '
            f'GT covered={len(matched_gt_keys)}/{total_relevant} (R@{k_actual}={recall:.2f}), '
            f'RR={rr:.2f}, NDCG@{k_actual}={ndcg:.2f}'
        ),
    }


def evaluate_faithfulness(answer: str, contexts: list[str]) -> dict:
    """Evaluate sentence-level grounding of answer against retrieved contexts (heuristic)."""
    if not (answer or '').strip() or not contexts:
        return {
            'available': False,
            'score': None,
            'supported_claims': 0,
            'total_claims': 0,
            'unsupported_claims': [],
            'unsupported_numbers': [],
            'method': 'Unavailable: retrieved contexts not provided.',
            'classification': 'heuristic',
            'status': 'Unavailable',
        }

    sentences = _split_sentences(answer)
    if not sentences:
        sentences = [answer.strip()]

    joined_context = ' '.join(contexts)
    context_tokens = set(_tokenize_content(joined_context))
    context_numbers = _extract_numbers(joined_context)
    answer_numbers = _extract_numbers(answer)
    unsupported_numbers = sorted(answer_numbers - context_numbers)

    supported_scores: list[float] = []
    unsupported_claims: list[str] = []
    claim_breakdown: list[dict] = []

    for sent in sentences:
        sent_tokens = _tokenize_content(sent)
        sent_nums = _extract_numbers(sent)
        if not sent_tokens and not sent_nums:
            continue

        # Check token overlap against union of contexts + max sentence similarity
        token_cov = len(set(sent_tokens) & context_tokens) / len(set(sent_tokens)) if sent_tokens else 1.0
        max_sim, best_ctx_idx, _ = compute_pairwise_max_similarity(sent, contexts)
        num_penalty = 0.35 if (sent_nums - context_numbers) else 0.0
        claim_support = max(0.0, min(1.0, (0.55 * token_cov + 0.45 * max_sim) - num_penalty))
        supported_scores.append(claim_support)

        is_unsupported = claim_support < 0.42 or bool(sent_nums - context_numbers)
        if is_unsupported:
            unsupported_claims.append(sent[:240])
        claim_breakdown.append({
            'claim': sent[:220],
            'supported': not is_unsupported,
            'support_score': round(claim_support, 3),
            'best_context_preview': contexts[best_ctx_idx][:160] if best_ctx_idx is not None else None,
            'unsupported_numbers': sorted(sent_nums - context_numbers),
        })

    if not supported_scores:
        score = 0.0
    else:
        score = sum(supported_scores) / len(supported_scores)

    return {
        'available': True,
        'score': round(score, 4),
        'supported_claims': len(supported_scores) - len(unsupported_claims),
        'total_claims': len(supported_scores),
        'unsupported_claims': unsupported_claims,
        'unsupported_numbers': unsupported_numbers,
        'claim_breakdown': claim_breakdown,
        'method': f'Heuristic claim-grounding ({active_similarity_backend()} + token/number verification)',
        'classification': 'heuristic',
        'status': 'Estimated',
    }


def evaluate_answer_quality(
    *,
    question: str,
    actual_answer: str,
    expected_answer: str | None = None,
    retrieved_contexts: list[str] | None = None,
    reference_contexts: list[str] | None = None,
) -> dict:
    """Compute deterministic + heuristic answer quality metrics without fabricating missing inputs."""
    ans = (actual_answer or '').strip()
    exp = (expected_answer or '').strip()
    ret_ctxs = [c.strip() for c in (retrieved_contexts or []) if c and c.strip()]
    ref_ctxs = [c.strip() for c in (reference_contexts or []) if c and c.strip()]

    # Semantic similarity & Answer correctness (requires expected_answer)
    correctness_proof = None
    if ans and exp:
        sem_sim, sim_backend = compute_text_similarity(ans, exp)
        tok_f1 = _token_f1(ans, exp)
        exp_nums = _extract_numbers(exp)
        ans_nums = _extract_numbers(ans)
        if exp_nums:
            num_score = len(exp_nums & ans_nums) / len(exp_nums)
        else:
            num_score = 1.0 if not _is_refusal(ans) else 0.0

        correctness = round(min(1.0, max(0.0, 0.55 * sem_sim + 0.30 * tok_f1 + 0.15 * num_score)), 4)
        refusal_penalized = False
        if _is_refusal(ans) and not _is_refusal(exp):
            correctness = round(min(correctness, 0.15), 4)
            refusal_penalized = True

        exp_tok_set = set(_tokenize_content(exp))
        ans_tok_set = set(_tokenize_content(ans))
        correctness_proof = {
            'formula': (
                f'0.55 * {sem_sim:.2f} (sim) + 0.30 * {tok_f1:.2f} (token_f1) '
                f'+ 0.15 * {num_score:.2f} (num_match) = {correctness:.2f}'
                + (' [refusal capped <= 0.15]' if refusal_penalized else '')
            ),
            'matched_key_tokens': sorted(exp_tok_set & ans_tok_set)[:20],
            'missing_key_tokens': sorted(exp_tok_set - ans_tok_set)[:20],
            'expected_numbers': sorted(exp_nums),
            'actual_numbers': sorted(ans_nums),
            'refusal_detected': refusal_penalized,
        }
    else:
        sem_sim = None
        sim_backend = active_similarity_backend()
        correctness = None

    # Answer relevance (question vs actual_answer)
    if ans:
        q_sim, _ = compute_text_similarity(question, ans)
        ans_tokens = _tokenize_content(ans)
        q_tokens = set(_tokenize_content(question))
        q_overlap = len(set(ans_tokens) & q_tokens) / len(q_tokens) if q_tokens else 0.0
        length_factor = min(1.0, len(ans_tokens) / 6.0)
        rel_score = 0.50 * q_sim + 0.30 * q_overlap + 0.20 * length_factor
        if _is_refusal(ans):
            rel_score = min(rel_score, 0.25)
        answer_relevance = round(min(1.0, max(0.0, rel_score)), 4)
    else:
        answer_relevance = 0.0

    # Completeness (coverage of expected_answer or reference_contexts)
    completeness = None
    completeness_source = None
    target_texts = [exp] if exp else ref_ctxs
    if ans and target_texts:
        completeness_source = 'expected_answer' if exp else 'reference_contexts'
        target_sentences = []
        for t in target_texts:
            target_sentences.extend(_split_sentences(t) or [t])
        ans_tokens_set = set(_tokenize_content(ans))
        covered_scores = []
        for ts in target_sentences:
            ts_tokens = set(_tokenize_content(ts))
            tok_rec = len(ts_tokens & ans_tokens_set) / len(ts_tokens) if ts_tokens else 0.0
            s_sim, _ = compute_text_similarity(ans, ts)
            covered_scores.append(max(tok_rec, s_sim))
        completeness = round(sum(covered_scores) / len(covered_scores), 4) if covered_scores else 0.0
        if _is_refusal(ans):
            completeness = round(min(completeness, 0.15), 4)

    # Context relevance (question vs retrieved_contexts)
    if ret_ctxs:
        ctx_sims = [compute_text_similarity(question, c)[0] for c in ret_ctxs]
        context_relevance = round(sum(ctx_sims) / len(ctx_sims), 4)
    else:
        context_relevance = None

    # Faithfulness (actual_answer vs retrieved_contexts)
    faithfulness = evaluate_faithfulness(ans, ret_ctxs)

    # Hallucination indicators (against retrieved_contexts, or fallback to reference_contexts + expected_answer)
    grounding_pool = ret_ctxs if ret_ctxs else (ref_ctxs + ([exp] if exp else []))
    hallucination_flags: list[str] = []
    hallucination_risk: float | None = None
    if ans and grounding_pool:
        pool_text = ' '.join(grounding_pool)
        pool_nums = _extract_numbers(pool_text)
        ans_nums = _extract_numbers(ans)
        extra_nums = sorted(ans_nums - pool_nums)
        if extra_nums:
            hallucination_flags.append(f'Unsupported numeric values in answer: {", ".join(extra_nums)}')

        if faithfulness['available']:
            for claim in faithfulness['unsupported_claims'][:3]:
                hallucination_flags.append(f'Unsupported claim: "{claim}"')
            base_risk = 1.0 - float(faithfulness['score'])
        else:
            sim_to_ref, _, _ = compute_pairwise_max_similarity(ans, grounding_pool)
            base_risk = max(0.0, 1.0 - sim_to_ref)

        if extra_nums:
            base_risk = max(base_risk, 0.65)
        if exp and correctness is not None and correctness < 0.35 and not _is_refusal(ans):
            hallucination_flags.append('Answer diverges substantially from expected ground-truth answer.')
            base_risk = max(base_risk, 0.6)
        hallucination_risk = round(min(1.0, max(0.0, base_risk)), 4)

    return {
        'answer_correctness': correctness,
        'correctness_proof': correctness_proof,
        'semantic_similarity': sem_sim,
        'similarity_backend': sim_backend,
        'answer_relevance': answer_relevance,
        'completeness': completeness,
        'completeness_source': completeness_source,
        'context_relevance': context_relevance,
        'faithfulness': faithfulness,
        'hallucination_risk': hallucination_risk,
        'hallucination_flags': hallucination_flags,
    }


def classify_failures(
    *,
    success: bool,
    error_type: str | None,
    error_message: str | None,
    actual_answer: str | None,
    expected_answer: str | None,
    retrieved_items: list[dict],
    citations: list[dict | str],
    relevant_doc_ids: list[str],
    relevant_chunk_ids: list[int],
    answer_metrics: dict,
    retrieval_metrics: dict,
    thresholds: dict | None = None,
) -> list[dict]:
    """Derive evidence-backed failure categories and explicitly tag classification method."""
    thresh = thresholds or {}
    c_thresh = float(thresh.get('correctness_threshold', 0.60))
    f_thresh = float(thresh.get('faithfulness_threshold', 0.55))
    r_thresh = float(thresh.get('relevance_threshold', 0.45))

    failures: list[dict] = []

    if not success:
        if error_type == 'timeout':
            failures.append({
                'category': 'api_timeout',
                'severity': 'critical',
                'classification_method': 'api_error',
                'reason': error_message or 'External RAG API request timed out.',
                'evidence': {'error_type': error_type},
            })
        else:
            failures.append({
                'category': 'invalid_api_response',
                'severity': 'critical',
                'classification_method': 'api_error',
                'reason': error_message or 'External RAG API returned an invalid or error response.',
                'evidence': {'error_type': error_type},
            })
        return failures

    ans = (actual_answer or '').strip()
    if not ans:
        failures.append({
            'category': 'invalid_api_response',
            'severity': 'high',
            'classification_method': 'deterministic',
            'reason': 'RAG system returned an empty answer.',
            'evidence': {},
        })
        return failures

    # Retrieval failure & irrelevant context
    if retrieval_metrics.get('available'):
        recall = retrieval_metrics.get('recall_at_k')
        if recall is not None and recall == 0.0:
            failures.append({
                'category': 'retrieval_failure',
                'severity': 'high',
                'classification_method': (
                    'deterministic'
                    if retrieval_metrics.get('method', '').startswith('deterministic')
                    else 'heuristic'
                ),
                'reason': 'None of the expected ground-truth documents/chunks were retrieved in top-K.',
                'evidence': {
                    'recall_at_k': recall,
                    'method': retrieval_metrics.get('method'),
                },
            })

    ctx_rel = answer_metrics.get('context_relevance')
    if ctx_rel is not None and ctx_rel < 0.20:
        failures.append({
            'category': 'irrelevant_context',
            'severity': 'medium',
            'classification_method': 'heuristic',
            'reason': f'Retrieved contexts have low relevance to the question (score {ctx_rel:.2f} < 0.20).',
            'evidence': {'context_relevance': ctx_rel},
        })

    # Faithfulness & hallucinations
    faith = answer_metrics.get('faithfulness') or {}
    faith_score = faith.get('score')
    hall_risk = answer_metrics.get('hallucination_risk')
    hall_flags = answer_metrics.get('hallucination_flags') or []

    if faith_score is not None and faith_score < f_thresh:
        failures.append({
            'category': 'unsupported_answer',
            'severity': 'high',
            'classification_method': 'heuristic',
            'reason': (
                f'Answer faithfulness estimate ({faith_score:.2f}) is below threshold ({f_thresh:.2f}) '
                'relative to retrieved contexts.'
            ),
            'evidence': {
                'faithfulness_score': faith_score,
                'unsupported_claims': faith.get('unsupported_claims', [])[:3],
            },
        })

    if (hall_risk is not None and hall_risk >= 0.55) or bool(faith.get('unsupported_numbers')):
        failures.append({
            'category': 'hallucinated_information',
            'severity': 'high',
            'classification_method': 'heuristic',
            'reason': '; '.join(hall_flags[:3]) or f'Elevated hallucination risk estimate ({hall_risk:.2f}).',
            'evidence': {
                'hallucination_risk': hall_risk,
                'flags': hall_flags[:5],
            },
        })

    # Citation mismatch (deterministic when relevant_doc_ids and citations are both provided)
    if relevant_doc_ids and citations:
        expected_docs = {str(d).strip().lower() for d in relevant_doc_ids if str(d).strip()}
        cited_docs = set()
        for c in citations:
            if isinstance(c, dict):
                name = str(c.get('filename') or c.get('doc_id') or c.get('source') or '').strip().lower()
            else:
                name = str(c).strip().lower()
            if name:
                cited_docs.add(name)
        if cited_docs and not any(exp in cited or cited in exp for exp in expected_docs for cited in cited_docs):
            failures.append({
                'category': 'citation_mismatch',
                'severity': 'medium',
                'classification_method': 'deterministic',
                'reason': 'Returned citations do not match expected reference document IDs.',
                'evidence': {'expected_docs': sorted(expected_docs), 'cited_docs': sorted(cited_docs)},
            })

    # Answer correctness & completeness
    correctness = answer_metrics.get('answer_correctness')
    if correctness is not None and correctness < c_thresh:
        failures.append({
            'category': 'incorrect_answer',
            'severity': 'high',
            'classification_method': 'heuristic',
            'reason': f'Answer correctness ({correctness:.2f}) is below threshold ({c_thresh:.2f}).',
            'evidence': {'answer_correctness': correctness, 'expected_answer': expected_answer},
        })

    completeness = answer_metrics.get('completeness')
    if completeness is not None and completeness < 0.50:
        failures.append({
            'category': 'missing_information',
            'severity': 'medium',
            'classification_method': 'heuristic',
            'reason': f'Answer covers insufficient ground-truth information (completeness {completeness:.2f} < 0.50).',
            'evidence': {'completeness': completeness},
        })

    ans_rel = answer_metrics.get('answer_relevance')
    if ans_rel is not None and ans_rel < r_thresh and not any(f['category'] == 'incorrect_answer' for f in failures):
        failures.append({
            'category': 'incorrect_answer',
            'severity': 'medium',
            'classification_method': 'heuristic',
            'reason': f'Answer relevance ({ans_rel:.2f}) is below threshold ({r_thresh:.2f}).',
            'evidence': {'answer_relevance': ans_rel},
        })

    return failures


def aggregate_benchmark_metrics(results: list[dict]) -> dict:
    """Compute run-level averages, P50/P95 latency, IR macro-averages, error rate, and token/cost totals."""
    total = len(results)
    if total == 0:
        return {
            'total_questions': 0,
            'success_count': 0,
            'error_count': 0,
            'success_rate': None,
            'error_rate': None,
            'avg_latency_ms': None,
            'p50_latency_ms': None,
            'p95_latency_ms': None,
        }

    successes = [r for r in results if r.get('success')]
    latencies = [float(r['latency_ms']) for r in results if r.get('latency_ms') is not None]

    def _mean(values: list[float | None]) -> float | None:
        clean = [float(v) for v in values if v is not None]
        return round(sum(clean) / len(clean), 4) if clean else None

    avg_lat = round(float(np.mean(latencies)), 2) if latencies else None
    p50_lat = round(float(np.percentile(latencies, 50)), 2) if latencies else None
    p95_lat = round(float(np.percentile(latencies, 95)), 2) if latencies else None

    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_tokens = 0
    has_tokens = False
    costs = []

    for r in results:
        tu = r.get('token_usage')
        if isinstance(tu, dict):
            pt = tu.get('prompt_tokens') or tu.get('input_tokens')
            ct = tu.get('completion_tokens') or tu.get('output_tokens')
            tt = tu.get('total_tokens')
            if pt is not None or ct is not None or tt is not None:
                has_tokens = True
                total_prompt_tokens += int(pt or 0)
                total_completion_tokens += int(ct or 0)
                total_tokens += int(tt if tt is not None else (int(pt or 0) + int(ct or 0)))
        if r.get('estimated_cost_usd') is not None:
            costs.append(float(r['estimated_cost_usd']))

    return {
        'total_questions': total,
        'success_count': len(successes),
        'error_count': total - len(successes),
        'success_rate': round(len(successes) / total, 4),
        'error_rate': round((total - len(successes)) / total, 4),
        'avg_latency_ms': avg_lat,
        'p50_latency_ms': p50_lat,
        'p95_latency_ms': p95_lat,
        'avg_correctness': _mean([r.get('metrics', {}).get('answer_correctness') for r in successes]),
        'avg_semantic_similarity': _mean([r.get('metrics', {}).get('semantic_similarity') for r in successes]),
        'avg_answer_relevance': _mean([r.get('metrics', {}).get('answer_relevance') for r in successes]),
        'avg_completeness': _mean([r.get('metrics', {}).get('completeness') for r in successes]),
        'avg_context_relevance': _mean([r.get('metrics', {}).get('context_relevance') for r in successes]),
        'avg_faithfulness': _mean([
            (r.get('metrics', {}).get('faithfulness') or {}).get('score') for r in successes
        ]),
        'avg_hallucination_risk': _mean([r.get('metrics', {}).get('hallucination_risk') for r in successes]),
        'avg_precision_at_k': _mean([
            (r.get('metrics', {}).get('retrieval') or {}).get('precision_at_k') for r in successes
        ]),
        'avg_recall_at_k': _mean([
            (r.get('metrics', {}).get('retrieval') or {}).get('recall_at_k') for r in successes
        ]),
        'avg_f1_at_k': _mean([
            (r.get('metrics', {}).get('retrieval') or {}).get('f1_at_k') for r in successes
        ]),
        'mrr': _mean([
            (r.get('metrics', {}).get('retrieval') or {}).get('mrr') for r in successes
        ]),
        'map': _mean([
            (r.get('metrics', {}).get('retrieval') or {}).get('map') for r in successes
        ]),
        'avg_ndcg_at_k': _mean([
            (r.get('metrics', {}).get('retrieval') or {}).get('ndcg_at_k') for r in successes
        ]),
        'llm_judge_avg_correctness': _mean([
            (r.get('metrics', {}).get('llm_judge') or {}).get('correctness') for r in successes
        ]),
        'llm_judge_avg_faithfulness': _mean([
            (r.get('metrics', {}).get('llm_judge') or {}).get('faithfulness') for r in successes
        ]),
        'token_usage': (
            {
                'prompt_tokens': total_prompt_tokens,
                'completion_tokens': total_completion_tokens,
                'total_tokens': total_tokens,
            }
            if has_tokens
            else None
        ),
        'total_estimated_cost_usd': round(sum(costs), 6) if costs else None,
    }


# Keep legacy function name for backwards compatibility with existing scripts/tests
def evaluate_retrieval(retrieved_ids: list, relevant_ids: list):
    items = [{'chunk_id': cid} for cid in retrieved_ids]
    res = evaluate_retrieval_ir(retrieved_items=items, relevant_chunk_ids=relevant_ids)
    return {
        'precision': res['precision_at_k'],
        'recall': res['recall_at_k'],
        'f1': res['f1_at_k'],
        'mrr': res['mrr'],
        'map': res['map'],
        'ndcg_at_k': res['ndcg_at_k'],
        'status': 'Ground-truth based' if res['available'] else 'Ground truth not provided',
    }
