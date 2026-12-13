import csv
import io
import json
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _loads(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _build_recommendations(item: dict) -> list[str]:
    failures = item.get('failures') or []
    if not failures:
        return ['No issues detected; answer and retrieval metrics meet configured thresholds.']

    recs: list[str] = []
    cats = {f.get('category') for f in failures}
    if 'retrieval_failure' in cats or 'irrelevant_context' in cats:
        recs.append(
            'Improve retrieval: upload/index relevant documents, tune chunk size/overlap, increase top_k, or enable dense semantic embeddings.'
        )
    if 'hallucinated_information' in cats or 'unsupported_answer' in cats:
        recs.append(
            'Reduce hallucinations: tighten system prompt to answer strictly from retrieved context and lower LLM temperature (0.0-0.2).'
        )
    if 'incorrect_answer' in cats or 'missing_information' in cats:
        recs.append(
            'Improve answer completeness: verify the right chunk is ranked top-1 and instruct the generator to cover all key facts/numbers.'
        )
    if 'citation_mismatch' in cats:
        recs.append(
            'Fix citation mapping: ensure the RAG API returns accurate source document IDs matching retrieved chunks.'
        )
    if 'api_timeout' in cats or 'invalid_api_response' in cats:
        recs.append(
            'Fix API reliability: check target RAG endpoint health, timeout setting, and JSON answer field mapping.'
        )
    return recs


def build_benchmark_report_payload(run, results: list, system=None, dataset=None) -> dict:
    summary = _loads(run.summary_metrics_json, {})
    methodology = _loads(run.methodology_json, {})
    items = []
    failed_items = []
    category_counts: dict[str, int] = {}

    for r in results:
        metrics = _loads(r.metrics_json, {})
        failures = _loads(r.failure_reasons_json, [])
        for f in failures:
            cat = f.get('category', 'unknown')
            category_counts[cat] = category_counts.get(cat, 0) + 1

        row = {
            'question_result_id': r.id,
            'question': r.question,
            'expected_answer': r.expected_answer,
            'actual_answer': r.actual_answer,
            'retrieved_contexts': _loads(r.retrieved_contexts_json, []),
            'citations': _loads(r.citations_json, []),
            'reference_contexts': _loads(r.reference_contexts_json, []),
            'latency_ms': r.latency_ms,
            'http_status': r.http_status,
            'success': r.success,
            'error_type': r.error_type,
            'error_message': r.error_message,
            'token_usage': _loads(r.token_usage_json, None),
            'estimated_cost_usd': r.estimated_cost_usd,
            'metrics': metrics,
            'failures': failures,
        }
        row['recommendations'] = _build_recommendations(row)
        items.append(row)
        if failures:
            failed_items.append(row)

    return {
        'report_version': '2.1',
        'benchmark_run': {
            'id': run.id,
            'status': run.status,
            'system_name': run.system_name_snapshot,
            'system_type': getattr(system, 'system_type', None),
            'endpoint_url': getattr(system, 'endpoint_url', None),
            'dataset_name': run.dataset_name_snapshot,
            'dataset_description': getattr(dataset, 'description', None),
            'total_questions': run.total_questions,
            'completed_questions': run.completed_questions,
            'failed_questions': run.failed_questions,
            'llm_judge_used': run.llm_judge_used,
            'started_at': run.started_at.isoformat() if run.started_at else None,
            'completed_at': run.completed_at.isoformat() if run.completed_at else None,
        },
        'summary_metrics': summary,
        'failure_category_counts': category_counts,
        'failed_questions': failed_items,
        'question_results': items,
        'methodology': methodology,
    }


def _csv_val(val, unavailable_label: str = 'N/A'):
    return val if val is not None else unavailable_label


def generate_benchmark_csv(payload: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        'question_result_id',
        'question',
        'expected_answer',
        'actual_answer',
        'retrieved_contexts_count',
        'citations',
        'success',
        'latency_ms',
        'answer_correctness',
        'semantic_similarity',
        'answer_relevance',
        'completeness',
        'context_relevance',
        'faithfulness',
        'hallucination_risk',
        'precision_at_k',
        'recall_at_k',
        'f1_at_k',
        'mrr',
        'map',
        'ndcg_at_k',
        'estimated_cost_usd',
        'source_pages_and_verification',
        'correctness_proof_formula',
        'failure_categories',
        'failure_reasons',
        'improvement_recommendations',
        'error_message',
    ])
    for item in payload['question_results']:
        m = item.get('metrics') or {}
        ret = m.get('retrieval') or {}
        faith = m.get('faithfulness') or {}
        ctx_count = len(item.get('retrieved_contexts') or [])
        cites = ', '.join(
            str(c.get('filename') or c.get('source') or c) if isinstance(c, dict) else str(c)
            for c in (item.get('citations') or [])
        )
        cats = ', '.join(f.get('category', '') for f in item.get('failures') or []) or 'none'
        reasons = ' | '.join(f.get('reason', '') for f in item.get('failures') or []) or 'Passed all checks'
        recs = ' | '.join(item.get('recommendations') or [])
        sv = m.get('source_verification') or {}
        sv_pages = ', '.join(f"Page {p}" for p in (sv.get('page_numbers') or []))
        sv_text = sv.get('message') or (f'Pages: {sv_pages}' if sv_pages else 'N/A (no page metadata)')
        proof_formula = (m.get('correctness_proof') or {}).get('formula') or 'N/A'
        ret_na = 'N/A (no retrieved contexts)' if ctx_count == 0 else 'N/A (no ground truth)'

        writer.writerow([
            item.get('question_result_id'),
            item.get('question'),
            item.get('expected_answer') or 'N/A',
            item.get('actual_answer') or 'N/A',
            ctx_count,
            cites or 'none',
            item.get('success'),
            _csv_val(item.get('latency_ms'), 'N/A'),
            _csv_val(m.get('answer_correctness')),
            _csv_val(m.get('semantic_similarity')),
            _csv_val(m.get('answer_relevance')),
            _csv_val(m.get('completeness')),
            _csv_val(m.get('context_relevance'), 'N/A (no contexts)' if ctx_count == 0 else 'N/A'),
            _csv_val(faith.get('score'), 'N/A (no contexts)' if ctx_count == 0 else 'N/A'),
            _csv_val(m.get('hallucination_risk')),
            _csv_val(ret.get('precision_at_k'), ret_na),
            _csv_val(ret.get('recall_at_k'), ret_na),
            _csv_val(ret.get('f1_at_k'), ret_na),
            _csv_val(ret.get('mrr'), ret_na),
            _csv_val(ret.get('map'), ret_na),
            _csv_val(ret.get('ndcg_at_k'), ret_na),
            _csv_val(item.get('estimated_cost_usd'), 'N/A (no usage/pricing)'),
            sv_text,
            proof_formula,
            cats,
            reasons,
            recs,
            item.get('error_message') or 'none',
        ])
    return buf.getvalue()


def _fmt_pct(val) -> str:
    if val is None:
        return 'N/A'
    return f'{float(val) * 100:.1f}%'


def _fmt_num(val, suffix: str = '') -> str:
    if val is None:
        return 'N/A'
    return f'{val}{suffix}'


def _make_bar_chart(title: str, labels: list[str], values: list[float], y_max: float, bar_color) -> Drawing:
    drawing = Drawing(490, 180)
    drawing.add(String(0, 164, title, fontSize=10, fontName='Helvetica-Bold', fillColor=colors.HexColor('#1e293b')))
    chart = VerticalBarChart()
    chart.x = 35
    chart.y = 28
    chart.height = 122
    chart.width = 440
    chart.data = [values]
    chart.strokeColor = colors.HexColor('#cbd5e1')
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = y_max
    chart.valueAxis.valueStep = max(1, round(y_max / 5))
    chart.valueAxis.labels.fontSize = 7
    chart.categoryAxis.categoryNames = labels
    chart.categoryAxis.labels.fontSize = 7
    chart.categoryAxis.labels.boxAnchor = 'n'
    chart.bars[0].fillColor = bar_color
    chart.bars[0].strokeColor = bar_color
    drawing.add(chart)
    return drawing


def generate_benchmark_pdf(payload: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('TitleCustom', parent=styles['Title'], fontSize=17, textColor=colors.HexColor('#17192b'), spaceAfter=4)
    h2_style = ParagraphStyle('H2Custom', parent=styles['Heading2'], fontSize=12, textColor=colors.HexColor('#3730a3'), spaceBefore=12, spaceAfter=6)
    body_style = ParagraphStyle('BodyCustom', parent=styles['BodyText'], fontSize=9, leading=13, textColor=colors.HexColor('#272b3f'))
    small_style = ParagraphStyle('SmallCustom', parent=styles['BodyText'], fontSize=8, leading=11.5, textColor=colors.HexColor('#374151'))

    run_info = payload['benchmark_run']
    summary = payload.get('summary_metrics') or {}
    cat_counts = payload.get('failure_category_counts') or {}
    story = []

    story.append(Paragraph('RAG Quality & Benchmarking Lab — Detailed Evaluation Report', title_style))
    story.append(Paragraph(
        f"Run #{run_info['id']} &nbsp;|&nbsp; Status: <b>{run_info['status']}</b> &nbsp;|&nbsp; "
        f"Questions: {run_info['completed_questions']}/{run_info['total_questions']} &nbsp;|&nbsp; "
        f"Flagged Questions: {run_info['failed_questions']}",
        body_style,
    ))
    story.append(Spacer(1, 8))

    # System & Dataset table
    meta_rows = [
        ['RAG System', str(run_info.get('system_name') or '—'), 'Dataset', str(run_info.get('dataset_name') or '—')],
        ['System Type', str(run_info.get('system_type') or '—'), 'LLM Judge', 'Enabled' if run_info.get('llm_judge_used') else 'Disabled (local deterministic/heuristic)'],
        ['Started At', str(run_info.get('started_at') or '—')[:19], 'Completed At', str(run_info.get('completed_at') or '—')[:19]],
    ]
    meta_tbl = Table(meta_rows, colWidths=[1.1 * inch, 2.4 * inch, 1.1 * inch, 2.6 * inch])
    meta_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f3f4f6')),
        ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#f3f4f6')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(meta_tbl)

    story.append(Paragraph('Summary Metrics', h2_style))
    metric_rows = [
        ['Metric', 'Value', 'Metric', 'Value'],
        ['Answer Correctness', _fmt_pct(summary.get('avg_correctness')), 'Precision@K', _fmt_pct(summary.get('avg_precision_at_k'))],
        ['Semantic Similarity', _fmt_pct(summary.get('avg_semantic_similarity')), 'Recall@K', _fmt_pct(summary.get('avg_recall_at_k'))],
        ['Answer Relevance', _fmt_pct(summary.get('avg_answer_relevance')), 'F1@K', _fmt_pct(summary.get('avg_f1_at_k'))],
        ['Completeness', _fmt_pct(summary.get('avg_completeness')), 'MRR', _fmt_num(summary.get('mrr'))],
        ['Faithfulness (est.)', _fmt_pct(summary.get('avg_faithfulness')), 'MAP', _fmt_num(summary.get('map'))],
        ['Hallucination Risk', _fmt_pct(summary.get('avg_hallucination_risk')), 'NDCG@K', _fmt_num(summary.get('avg_ndcg_at_k'))],
        ['Avg / P50 Latency', f"{_fmt_num(summary.get('avg_latency_ms'), ' ms')} / {_fmt_num(summary.get('p50_latency_ms'), ' ms')}", 'P95 Latency', _fmt_num(summary.get('p95_latency_ms'), ' ms')],
        ['Success Rate', _fmt_pct(summary.get('success_rate')), 'Est. Cost (USD)', f"${summary['total_estimated_cost_usd']:.4f}" if summary.get('total_estimated_cost_usd') is not None else 'Unavailable'],
    ]
    metric_tbl = Table(metric_rows, colWidths=[1.8 * inch, 1.8 * inch, 1.8 * inch, 1.8 * inch])
    metric_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#17192b')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#d1d5db')),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(metric_tbl)
    story.append(Spacer(1, 10))

    # Chart 1: Quality & Retrieval Summary (%)
    story.append(Paragraph('Visual Analytics Charts', h2_style))
    q_labels = ['Correctness', 'Similarity', 'Relevance', 'Complete', 'Faithful', 'Prec@K', 'Recall@K']
    q_vals = [
        round((summary.get('avg_correctness') or 0) * 100, 1),
        round((summary.get('avg_semantic_similarity') or 0) * 100, 1),
        round((summary.get('avg_answer_relevance') or 0) * 100, 1),
        round((summary.get('avg_completeness') or 0) * 100, 1),
        round((summary.get('avg_faithfulness') or 0) * 100, 1),
        round((summary.get('avg_precision_at_k') or 0) * 100, 1),
        round((summary.get('avg_recall_at_k') or 0) * 100, 1),
    ]
    story.append(_make_bar_chart('1. Aggregate Quality & Retrieval Scores (%)', q_labels, q_vals, 100, colors.HexColor('#4f46e5')))
    story.append(Spacer(1, 6))

    # Chart 2: Per-Question Correctness (%)
    q_results = payload.get('question_results') or []
    if q_results:
        slice_res = q_results[:15]
        pq_labels = [f'Q{i}' for i in range(1, len(slice_res) + 1)]
        pq_vals = [round(((r.get('metrics') or {}).get('answer_correctness') or 0) * 100, 1) for r in slice_res]
        story.append(_make_bar_chart('2. Per-Question Answer Correctness (%)', pq_labels, pq_vals, 100, colors.HexColor('#059669')))
        story.append(Spacer(1, 6))

    # Chart 3: Failure Category Breakdown
    if cat_counts:
        f_labels = [k.replace('_', '\n')[:14] for k in cat_counts.keys()][:8]
        f_vals = [float(v) for v in list(cat_counts.values())[:8]]
        f_max = max(5.0, max(f_vals) + 1.0)
        story.append(_make_bar_chart('3. Failure Categories Breakdown (Count)', f_labels, f_vals, f_max, colors.HexColor('#dc2626')))
        story.append(Spacer(1, 6))

    # Actionable Diagnosis & What Needs Improvement
    story.append(Paragraph('Diagnostic Findings & What Needs Improvement', h2_style))
    if not cat_counts:
        story.append(Paragraph('All evaluated questions passed quality and grounding checks without flagged issues.', body_style))
    else:
        for cat, cnt in cat_counts.items():
            story.append(Paragraph(f"• <b>{cat.replace('_', ' ').title()}</b>: {cnt} question(s) flagged.", small_style))
        if summary.get('avg_precision_at_k') is None:
            story.append(Paragraph(
                '• <b>Notice:</b> Retrieval metrics and Faithfulness are N/A because the evaluated RAG system did not return retrieved contexts '
                '(e.g., Built-in Local RAG with no documents uploaded, or an external endpoint without contexts mapping).',
                small_style,
            ))

    failed = payload.get('failed_questions') or []
    story.append(Paragraph(f'Detailed Failed / Flagged Questions & Fix Recommendations ({len(failed)})', h2_style))
    if not failed:
        story.append(Paragraph('No failures were detected across this benchmark run.', body_style))
    else:
        for idx, item in enumerate(failed[:20], start=1):
            cats = ', '.join(f.get('category', '') for f in item.get('failures') or [])
            reasons = '; '.join(f.get('reason', '') for f in item.get('failures') or [])
            recs = ' '.join(item.get('recommendations') or [])
            proof = ((item.get('metrics') or {}).get('correctness_proof') or {}).get('formula') or ''
            story.append(Paragraph(
                f"<b>{idx}. Question:</b> {item.get('question', '')[:200]}<br/>"
                f"<b>Expected:</b> {(item.get('expected_answer') or 'N/A')[:180]}<br/>"
                f"<b>Actual:</b> {(item.get('actual_answer') or item.get('error_message') or 'N/A')[:180]}<br/>"
                f"<b>Categories:</b> {cats} &nbsp;|&nbsp; <b>Score Proof:</b> {proof or 'N/A'}<br/>"
                f"<b>Where It Failed:</b> {reasons[:260]}<br/>"
                f"<b>How to Fix:</b> {recs[:260]}",
                small_style,
            ))
            story.append(Spacer(1, 6))

    story.append(Paragraph('Evaluation Methodology & Disclosures', h2_style))
    for name, info in (payload.get('methodology') or {}).items():
        story.append(Paragraph(
            f"<b>{name}</b> ({info.get('type', 'metric')}): {info.get('description', '')}",
            small_style,
        ))
        story.append(Spacer(1, 3))

    doc.build(story)
    return buf.getvalue()
