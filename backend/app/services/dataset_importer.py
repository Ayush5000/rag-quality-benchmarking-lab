import csv
import io
import json
from typing import Any


def _parse_list_cell(raw: Any, *, as_ints: bool = False) -> list:
    if raw is None:
        return []
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        if text.startswith('['):
            parsed = json.loads(text)
            if not isinstance(parsed, list):
                raise ValueError('Expected a JSON array.')
            items = parsed
        elif '||' in text:
            items = [p.strip() for p in text.split('||') if p.strip()]
        elif ';' in text:
            items = [p.strip() for p in text.split(';') if p.strip()]
        elif as_ints and ',' in text:
            items = [p.strip() for p in text.split(',') if p.strip()]
        else:
            items = [text]
    elif as_ints and isinstance(raw, int):
        items = [raw]
    else:
        items = [str(raw)]

    if as_ints:
        out = []
        for item in items:
            val = int(item)
            if val < 0:
                raise ValueError('Chunk IDs must be non-negative integers.')
            out.append(val)
        return out
    return [str(item).strip() for item in items if str(item).strip()]


def parse_json_dataset(content: bytes) -> tuple[list[dict], list[dict]]:
    try:
        payload = json.loads(content.decode('utf-8-sig'))
    except Exception as exc:
        raise ValueError(f'Invalid UTF-8 JSON file: {exc}') from exc

    if isinstance(payload, dict):
        rows = payload.get('questions') or payload.get('items') or payload.get('data')
        if not isinstance(rows, list):
            raise ValueError('JSON object must contain a "questions" array.')
    elif isinstance(payload, list):
        rows = payload
    else:
        raise ValueError('JSON dataset must be an array or an object with a "questions" array.')

    return _validate_rows(rows)


def parse_csv_dataset(content: bytes) -> tuple[list[dict], list[dict]]:
    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError('CSV file must use UTF-8 encoding.') from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError('CSV file is missing a header row.')
    rows = [dict(row) for row in reader]
    return _validate_rows(rows)


def _validate_rows(rows: list[Any]) -> tuple[list[dict], list[dict]]:
    valid: list[dict] = []
    errors: list[dict] = []

    for idx, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            errors.append({'row': idx, 'field': 'row', 'error': 'Each dataset entry must be an object/row.'})
            continue

        # Normalize keys case-insensitively
        norm = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
        q = norm.get('question') or norm.get('query') or norm.get('prompt')
        if not q or not str(q).strip():
            errors.append({'row': idx, 'field': 'question', 'error': 'Question text is required and cannot be empty.'})
            continue
        q_str = str(q).strip()
        if len(q_str) > 4000:
            errors.append({'row': idx, 'field': 'question', 'error': 'Question exceeds 4000 characters.'})
            continue

        exp = norm.get('expected_answer') or norm.get('ground_truth') or norm.get('answer')
        exp_str = str(exp).strip() if exp is not None and str(exp).strip() else None

        try:
            ref_contexts = _parse_list_cell(
                norm.get('reference_contexts') if 'reference_contexts' in norm else norm.get('contexts'),
                as_ints=False,
            )
        except Exception as exc:
            errors.append({'row': idx, 'field': 'reference_contexts', 'error': f'Invalid reference_contexts: {exc}'})
            continue

        try:
            rel_docs = _parse_list_cell(
                norm.get('relevant_doc_ids') if 'relevant_doc_ids' in norm else norm.get('relevant_docs'),
                as_ints=False,
            )
        except Exception as exc:
            errors.append({'row': idx, 'field': 'relevant_doc_ids', 'error': f'Invalid relevant_doc_ids: {exc}'})
            continue

        try:
            rel_chunks = _parse_list_cell(norm.get('relevant_chunk_ids'), as_ints=True)
        except Exception as exc:
            errors.append({'row': idx, 'field': 'relevant_chunk_ids', 'error': f'Invalid relevant_chunk_ids: {exc}'})
            continue

        meta = norm.get('metadata') if isinstance(norm.get('metadata'), dict) else {}
        valid.append({
            'question': q_str,
            'expected_answer': exp_str,
            'reference_contexts': ref_contexts,
            'relevant_doc_ids': rel_docs,
            'relevant_chunk_ids': rel_chunks,
            'metadata': meta,
            'row_index': idx,
        })

    return valid, errors
