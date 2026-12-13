import copy
import json
import re
import time
from typing import Any
from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl
import httpx

from app.services.security import SSRFBlockedError, decrypt_secret_dict, validate_external_url

_TOKEN_RE = re.compile(r'([^[.\]]+)|\[(\d+|\*)\]')


def extract_path(data: Any, path: str | None) -> Any:
    """Resolve dot + bracket expressions like 'choices[0].message.content' or 'docs[*].text'."""
    if data is None or not path or not str(path).strip():
        return None
    tokens: list[tuple[str, str]] = []
    for match in _TOKEN_RE.finditer(path.strip()):
        if match.group(1) is not None:
            tokens.append(('key', match.group(1)))
        elif match.group(2) is not None:
            tokens.append(('idx', match.group(2)))

    def _walk(node: Any, pos: int) -> Any:
        if pos >= len(tokens):
            return node
        kind, val = tokens[pos]
        if kind == 'key':
            if isinstance(node, dict) and val in node:
                return _walk(node[val], pos + 1)
            return None
        if kind == 'idx':
            if not isinstance(node, list):
                return None
            if val == '*':
                return [_walk(item, pos + 1) for item in node]
            idx = int(val)
            if 0 <= idx < len(node):
                return _walk(node[idx], pos + 1)
            return None
        return None

    return _walk(data, 0)


def _substitute_template(node: Any, variables: dict[str, Any]) -> Any:
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            # Omit optional session_id key if variable is None and value is exact placeholder
            if v == '{{session_id}}' and variables.get('session_id') is None:
                continue
            out[k] = _substitute_template(v, variables)
        return out
    if isinstance(node, list):
        return [_substitute_template(item, variables) for item in node]
    if isinstance(node, str):
        if node == '{{top_k}}':
            return variables.get('top_k', 3)
        if node == '{{session_id}}':
            return variables.get('session_id')
        result = node
        for key, val in variables.items():
            if val is not None:
                result = result.replace(f'{{{{{key}}}}}', str(val))
            else:
                result = result.replace(f'{{{{{key}}}}}', '')
        return result
    return node


def _set_nested_field(target: dict, dot_path: str, value: Any):
    parts = [p.strip() for p in dot_path.split('.') if p.strip()]
    if not parts:
        target['query'] = value
        return
    curr = target
    for part in parts[:-1]:
        if part not in curr or not isinstance(curr[part], dict):
            curr[part] = {}
        curr = curr[part]
    curr[parts[-1]] = value


def _normalize_contexts(raw_contexts: Any, context_text_field: str | None = None) -> list[dict]:
    if raw_contexts is None:
        return []
    if isinstance(raw_contexts, str):
        return [{'text': raw_contexts, 'chunk_id': None, 'filename': None}] if raw_contexts.strip() else []
    if not isinstance(raw_contexts, list):
        return []

    normalized: list[dict] = []
    for idx, item in enumerate(raw_contexts):
        if isinstance(item, str):
            if item.strip():
                normalized.append({'text': item.strip(), 'chunk_id': idx, 'filename': None})
        elif isinstance(item, dict):
            text_val = None
            if context_text_field:
                text_val = extract_path(item, context_text_field)
            if text_val is None:
                for cand in ('text', 'content', 'page_content', 'chunk', 'passage', 'snippet'):
                    if isinstance(item.get(cand), str):
                        text_val = item[cand]
                        break
            if text_val and str(text_val).strip():
                normalized.append({
                    'text': str(text_val).strip(),
                    'chunk_id': item.get('chunk_id') if item.get('chunk_id') is not None else item.get('id'),
                    'doc_id': item.get('doc_id') or item.get('document_id'),
                    'filename': item.get('filename') or item.get('source') or item.get('title'),
                    'page_number': item.get('page_number') if item.get('page_number') is not None else item.get('page'),
                    'relevance_score': item.get('score') or item.get('relevance_score'),
                })
    return normalized


def _extract_page_from_text(label: str) -> int | None:
    m = re.search(r'(?:\bp\.|\bpage\s*)(\d+)\b', label or '', flags=re.IGNORECASE)
    return int(m.group(1)) if m else None


def _normalize_sources(raw_sources: Any) -> list[dict]:
    if raw_sources is None:
        return []
    if isinstance(raw_sources, str):
        s = raw_sources.strip()
        if not s:
            return []
        pg = _extract_page_from_text(s)
        return [{'source': s, **({'page_number': pg} if pg is not None else {})}]
    if not isinstance(raw_sources, list):
        return []
    out: list[dict] = []
    for item in raw_sources:
        if isinstance(item, str) and item.strip():
            s = item.strip()
            pg = _extract_page_from_text(s)
            out.append({'source': s, 'filename': s, **({'page_number': pg} if pg is not None else {})})
        elif isinstance(item, dict):
            name = item.get('filename') or item.get('source') or item.get('title') or item.get('doc_id') or json.dumps(item)[:120]
            pg = item.get('page_number') if item.get('page_number') is not None else item.get('page')
            if pg is None:
                pg = _extract_page_from_text(str(name))
            out.append({**item, 'source': str(name), **({'page_number': pg} if pg is not None else {})})
    return out


def _normalize_token_usage(raw_usage: Any) -> dict | None:
    if not isinstance(raw_usage, dict):
        return None
    pt = raw_usage.get('prompt_tokens', raw_usage.get('input_tokens'))
    ct = raw_usage.get('completion_tokens', raw_usage.get('output_tokens'))
    tt = raw_usage.get('total_tokens')
    if pt is None and ct is None and tt is None:
        return None
    pt_i = int(pt or 0)
    ct_i = int(ct or 0)
    tt_i = int(tt if tt is not None else pt_i + ct_i)
    return {'prompt_tokens': pt_i, 'completion_tokens': ct_i, 'total_tokens': tt_i}


def compute_cost_from_usage(
    *,
    direct_cost: Any,
    token_usage: dict | None,
    input_cost_per_1k: float | None,
    output_cost_per_1k: float | None,
) -> float | None:
    if direct_cost is not None:
        try:
            return round(float(direct_cost), 6)
        except (TypeError, ValueError):
            pass
    if token_usage and (input_cost_per_1k is not None or output_cost_per_1k is not None):
        in_rate = float(input_cost_per_1k or 0.0)
        out_rate = float(output_cost_per_1k or 0.0)
        cost = (token_usage.get('prompt_tokens', 0) / 1000.0) * in_rate + (
            token_usage.get('completion_tokens', 0) / 1000.0
        ) * out_rate
        return round(cost, 6)
    return None


def invoke_external_rag(
    system: Any,
    query: str,
    *,
    session_id: str | None = None,
    top_k: int | None = None,
    http_client: httpx.Client | None = None,
) -> dict:
    """Invoke a configured external RAG REST API safely with SSRF validation and response mapping."""
    endpoint = (getattr(system, 'endpoint_url', None) or '').strip()
    try:
        safe_url = validate_external_url(endpoint)
    except SSRFBlockedError as exc:
        return {
            'success': False,
            'error_type': 'ssrf_blocked',
            'error_message': str(exc),
            'http_status': None,
            'latency_ms': 0.0,
            'answer': None,
            'contexts': [],
            'sources': [],
            'session_id': session_id,
            'token_usage': None,
            'estimated_cost_usd': None,
            'raw_response_preview': None,
        }

    # Build headers safely without logging credentials
    headers: dict[str, str] = {'Accept': 'application/json'}
    raw_headers = getattr(system, 'headers_json', None)
    if raw_headers:
        try:
            parsed_headers = json.loads(raw_headers) if isinstance(raw_headers, str) else raw_headers
            if isinstance(parsed_headers, dict):
                for k, v in parsed_headers.items():
                    if str(k).strip():
                        headers[str(k).strip()] = str(v)
        except Exception:
            pass

    creds = decrypt_secret_dict(getattr(system, 'encrypted_credentials', None))
    auth_type = (getattr(system, 'auth_type', 'none') or 'none').lower()
    auth_header = (getattr(system, 'auth_header_name', None) or '').strip()
    secret_val = creds.get('token') or creds.get('api_key') or creds.get('value') or ''

    if auth_type == 'bearer' and secret_val:
        headers['Authorization'] = f'Bearer {secret_val}'
    elif auth_type == 'api_key_header' and secret_val:
        headers[auth_header or 'X-API-Key'] = secret_val
    elif auth_type == 'custom_header' and secret_val and auth_header:
        headers[auth_header] = secret_val

    effective_top_k = top_k if top_k is not None else (getattr(system, 'top_k_default', 3) or 3)
    variables = {'query': query, 'session_id': session_id, 'top_k': effective_top_k}

    # Optional URL query parameter mapping
    query_param_name = (getattr(system, 'query_param_name', None) or '').strip()
    target_url = safe_url
    if query_param_name:
        parsed = urlparse(safe_url)
        existing_qs = parse_qsl(parsed.query, keep_blank_values=True)
        existing_qs.append((query_param_name, query))
        target_url = urlunparse(parsed._replace(query=urlencode(existing_qs)))

    # Request JSON body
    http_method = (getattr(system, 'http_method', 'POST') or 'POST').upper()
    body_payload: dict | None = None
    if http_method != 'GET':
        headers.setdefault('Content-Type', 'application/json')
        tmpl_raw = getattr(system, 'request_template_json', None)
        if tmpl_raw and str(tmpl_raw).strip():
            try:
                tmpl_obj = json.loads(tmpl_raw) if isinstance(tmpl_raw, str) else copy.deepcopy(tmpl_raw)
                body_payload = _substitute_template(tmpl_obj, variables)
            except Exception:
                body_payload = None
        if body_payload is None:
            body_payload = {}
            q_field = (getattr(system, 'query_field', None) or 'query').strip()
            _set_nested_field(body_payload, q_field, query)
            if session_id and getattr(system, 'session_id_field', None):
                _set_nested_field(body_payload, system.session_id_field, session_id)

    timeout = float(getattr(system, 'timeout_seconds', 30.0) or 30.0)
    timeout = max(1.0, min(120.0, timeout))

    start = time.perf_counter()
    try:
        if http_client is not None:
            resp = http_client.request(http_method, target_url, headers=headers, json=body_payload)
        else:
            with httpx.Client(timeout=timeout, follow_redirects=False) as client:
                resp = client.request(http_method, target_url, headers=headers, json=body_payload)
    except httpx.TimeoutException:
        latency = round((time.perf_counter() - start) * 1000, 2)
        return {
            'success': False,
            'error_type': 'timeout',
            'error_message': f'External API request timed out after {timeout:.0f}s.',
            'http_status': None,
            'latency_ms': latency,
            'answer': None,
            'contexts': [],
            'sources': [],
            'session_id': session_id,
            'token_usage': None,
            'estimated_cost_usd': None,
            'raw_response_preview': None,
        }
    except httpx.HTTPError as exc:
        latency = round((time.perf_counter() - start) * 1000, 2)
        return {
            'success': False,
            'error_type': 'connection_error',
            'error_message': f'Network error connecting to external API: {type(exc).__name__}.',
            'http_status': None,
            'latency_ms': latency,
            'answer': None,
            'contexts': [],
            'sources': [],
            'session_id': session_id,
            'token_usage': None,
            'estimated_cost_usd': None,
            'raw_response_preview': None,
        }

    latency = round((time.perf_counter() - start) * 1000, 2)

    if resp.is_redirect or 300 <= resp.status_code < 400:
        return {
            'success': False,
            'error_type': 'ssrf_redirect_blocked',
            'error_message': 'External API returned a redirect response, which is blocked by SSRF protections.',
            'http_status': resp.status_code,
            'latency_ms': latency,
            'answer': None,
            'contexts': [],
            'sources': [],
            'session_id': session_id,
            'token_usage': None,
            'estimated_cost_usd': None,
            'raw_response_preview': None,
        }

    raw_preview = resp.text[:1500]
    if resp.status_code >= 400:
        return {
            'success': False,
            'error_type': 'http_error',
            'error_message': f'External API returned HTTP {resp.status_code}.',
            'http_status': resp.status_code,
            'latency_ms': latency,
            'answer': None,
            'contexts': [],
            'sources': [],
            'session_id': session_id,
            'token_usage': None,
            'estimated_cost_usd': None,
            'raw_response_preview': raw_preview,
        }

    try:
        data = resp.json()
    except ValueError:
        return {
            'success': False,
            'error_type': 'invalid_json',
            'error_message': 'External API returned non-JSON response.',
            'http_status': resp.status_code,
            'latency_ms': latency,
            'answer': None,
            'contexts': [],
            'sources': [],
            'session_id': session_id,
            'token_usage': None,
            'estimated_cost_usd': None,
            'raw_response_preview': raw_preview,
        }

    answer_path = getattr(system, 'answer_field', 'answer') or 'answer'
    raw_answer = extract_path(data, answer_path)
    if raw_answer is None or (isinstance(raw_answer, str) and not raw_answer.strip()):
        return {
            'success': False,
            'error_type': 'missing_answer_field',
            'error_message': f'Could not extract a non-empty answer at field path "{answer_path}".',
            'http_status': resp.status_code,
            'latency_ms': latency,
            'answer': None,
            'contexts': [],
            'sources': [],
            'session_id': session_id,
            'token_usage': None,
            'estimated_cost_usd': None,
            'raw_response_preview': raw_preview,
        }

    answer_text = raw_answer if isinstance(raw_answer, str) else json.dumps(raw_answer)

    contexts_path = getattr(system, 'contexts_field', None)
    raw_contexts = extract_path(data, contexts_path) if contexts_path else None
    contexts = _normalize_contexts(raw_contexts, getattr(system, 'context_text_field', None))

    sources_path = getattr(system, 'sources_field', None)
    raw_sources = extract_path(data, sources_path) if sources_path else None
    sources = _normalize_sources(raw_sources)

    # Enrich plain-string contexts with source filenames when positional or single-source mapping is clear
    if contexts and sources:
        if len(sources) == len(contexts):
            for ctx_item, src_item in zip(contexts, sources):
                if not ctx_item.get('filename') and not ctx_item.get('doc_id'):
                    ctx_item['filename'] = src_item.get('filename') or src_item.get('source')
        elif len(sources) == 1:
            single_name = sources[0].get('filename') or sources[0].get('source')
            for ctx_item in contexts:
                if not ctx_item.get('filename') and not ctx_item.get('doc_id'):
                    ctx_item['filename'] = single_name

    sess_path = getattr(system, 'session_id_field', None)
    returned_session_id = extract_path(data, sess_path) if sess_path else None
    effective_session_id = str(returned_session_id) if returned_session_id else session_id

    usage_path = getattr(system, 'token_usage_field', None)
    raw_usage = extract_path(data, usage_path) if usage_path else (data.get('usage') if isinstance(data, dict) else None)
    token_usage = _normalize_token_usage(raw_usage)

    cost_path = getattr(system, 'cost_field', None)
    direct_cost = extract_path(data, cost_path) if cost_path else None
    est_cost = compute_cost_from_usage(
        direct_cost=direct_cost,
        token_usage=token_usage,
        input_cost_per_1k=getattr(system, 'input_cost_per_1k', None),
        output_cost_per_1k=getattr(system, 'output_cost_per_1k', None),
    )

    return {
        'success': True,
        'error_type': None,
        'error_message': None,
        'http_status': resp.status_code,
        'latency_ms': latency,
        'answer': answer_text.strip(),
        'contexts': contexts,
        'sources': sources,
        'session_id': effective_session_id,
        'token_usage': token_usage,
        'estimated_cost_usd': est_cost,
        'raw_response_preview': raw_preview,
    }
