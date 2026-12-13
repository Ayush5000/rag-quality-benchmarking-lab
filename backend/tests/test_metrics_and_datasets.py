import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.dataset_importer import parse_csv_dataset, parse_json_dataset
from app.services.evaluator import (
    aggregate_benchmark_metrics,
    classify_failures,
    evaluate_answer_quality,
    evaluate_retrieval_ir,
)


def test_retrieval_ir_exact_calculations():
    # Suppose relevant = {10, 20, 30} (3 relevant docs)
    # Retrieved order: [99, 10, 88, 30, 77] (K=5, hits at rank 2 and rank 4)
    retrieved = [{'chunk_id': cid} for cid in [99, 10, 88, 30, 77]]
    res = evaluate_retrieval_ir(retrieved_items=retrieved, relevant_chunk_ids=[10, 20, 30], top_k=5)

    assert res['available'] is True
    assert res['precision_at_k'] == round(2 / 5, 4)
    assert len(res['rank_breakdown']) == 5
    assert res['rank_breakdown'][1]['relevant'] is True
    assert 'formula_summary' in res
    assert res['recall_at_k'] == round(2 / 3, 4)
    expected_f1 = 2 * (2 / 5) * (2 / 3) / ((2 / 5) + (2 / 3))
    assert res['f1_at_k'] == round(expected_f1, 4)
    assert res['mrr'] == round(1 / 2, 4)  # first hit at rank 2
    expected_ap = ((1 / 2) + (2 / 4)) / 3
    assert res['map'] == round(expected_ap, 4)
    dcg = (1 / math.log2(2 + 1)) + (1 / math.log2(4 + 1))
    idcg = (1 / math.log2(1 + 1)) + (1 / math.log2(2 + 1)) + (1 / math.log2(3 + 1))
    assert res['ndcg_at_k'] == round(dcg / idcg, 4)


def test_missing_contexts_marks_metrics_unavailable():
    ret = evaluate_retrieval_ir(retrieved_items=[], relevant_chunk_ids=[0, 1])
    assert ret['available'] is False
    assert ret['precision_at_k'] is None
    assert ret['ndcg_at_k'] is None

    ans = evaluate_answer_quality(
        question='What is the refund period?',
        actual_answer='Customers can return products within 7 days.',
        expected_answer='Seven days.',
        retrieved_contexts=[],
    )
    assert ans['answer_correctness'] is not None
    assert ans['context_relevance'] is None
    assert ans['faithfulness']['available'] is False
    assert ans['faithfulness']['score'] is None


def test_failure_classification_detects_hallucination_and_incorrect_answer():
    ans_metrics = evaluate_answer_quality(
        question='How many days do customers have to request a refund?',
        actual_answer='Customers have 90 days for an instant cash refund without receipt.',
        expected_answer='Customers can request a refund within 7 days of delivery.',
        retrieved_contexts=['Customers can request a refund within 7 days of delivery.'],
    )
    ret_metrics = evaluate_retrieval_ir(
        retrieved_items=[{'doc_id': 'wrong_doc.pdf', 'text': 'Unrelated shipping info'}],
        relevant_doc_ids=['refund_policy.pdf'],
    )
    failures = classify_failures(
        success=True,
        error_type=None,
        error_message=None,
        actual_answer='Customers have 90 days for an instant cash refund without receipt.',
        expected_answer='Customers can request a refund within 7 days of delivery.',
        retrieved_items=[{'doc_id': 'wrong_doc.pdf'}],
        citations=[{'filename': 'wrong_doc.pdf'}],
        relevant_doc_ids=['refund_policy.pdf'],
        relevant_chunk_ids=[],
        answer_metrics=ans_metrics,
        retrieval_metrics=ret_metrics,
    )
    cats = {f['category'] for f in failures}
    assert 'hallucinated_information' in cats
    assert 'retrieval_failure' in cats
    assert 'citation_mismatch' in cats
    assert 'incorrect_answer' in cats


def test_aggregate_percentiles_and_cost():
    summary = aggregate_benchmark_metrics([
        {
            'success': True,
            'latency_ms': 100.0,
            'token_usage': {'prompt_tokens': 50, 'completion_tokens': 25, 'total_tokens': 75},
            'estimated_cost_usd': 0.001,
            'metrics': {'answer_correctness': 0.8, 'answer_relevance': 0.9, 'retrieval': {'precision_at_k': 1.0}},
        },
        {
            'success': True,
            'latency_ms': 300.0,
            'token_usage': {'prompt_tokens': 50, 'completion_tokens': 25, 'total_tokens': 75},
            'estimated_cost_usd': 0.002,
            'metrics': {'answer_correctness': 0.6, 'answer_relevance': 0.7, 'retrieval': {'precision_at_k': 0.5}},
        },
        {
            'success': False,
            'latency_ms': 500.0,
            'token_usage': None,
            'estimated_cost_usd': None,
            'metrics': {},
        },
    ])
    assert summary['total_questions'] == 3
    assert summary['success_count'] == 2
    assert summary['error_count'] == 1
    assert summary['avg_latency_ms'] == 300.0
    assert summary['p50_latency_ms'] == 300.0
    assert summary['p95_latency_ms'] == 480.0
    assert summary['avg_correctness'] == 0.7
    assert summary['token_usage']['total_tokens'] == 150
    assert summary['total_estimated_cost_usd'] == 0.003


def test_dataset_csv_and_json_validation():
    csv_bytes = (
        'question,expected_answer,reference_contexts,relevant_doc_ids,relevant_chunk_ids\n'
        '"What is the refund window?","7 days","Customers get 7 days.",refund_policy.pdf,"0,1"\n'
        '"","Missing question should fail","","",\n'
        '"Bad chunk id","Answer","","","not-an-int"\n'
    ).encode('utf-8')
    valid, errors = parse_csv_dataset(csv_bytes)
    assert len(valid) == 1
    assert valid[0]['relevant_chunk_ids'] == [0, 1]
    assert len(errors) == 2
    assert errors[0]['field'] == 'question'
    assert errors[1]['field'] == 'relevant_chunk_ids'

    json_bytes = (
        b'{"questions":[{"question":"Q1","expected_answer":"A1","reference_contexts":["C1"]},{"expected_answer":"No question"}]}'
    )
    j_valid, j_errors = parse_json_dataset(json_bytes)
    assert len(j_valid) == 1
    assert len(j_errors) == 1
