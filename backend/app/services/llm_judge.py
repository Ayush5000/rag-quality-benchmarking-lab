import json
import re
import httpx

from app.services.security import SSRFBlockedError, validate_external_url


def evaluate_with_llm_judge(
    *,
    base_url: str,
    api_key: str,
    model: str,
    question: str,
    actual_answer: str,
    expected_answer: str | None = None,
    retrieved_contexts: list[str] | None = None,
    timeout_seconds: float = 25.0,
) -> dict:
    """Optional OpenAI-compatible LLM-as-a-judge evaluator.

    Returns structured scores only when configured and reachable; never fabricates scores.
    """
    if not base_url or not api_key or not model:
        return {'available': False, 'reason': 'LLM judge is not configured.'}

    endpoint = base_url.rstrip('/')
    if not endpoint.endswith('/chat/completions'):
        endpoint = f'{endpoint}/chat/completions'

    try:
        safe_url = validate_external_url(endpoint)
    except SSRFBlockedError as exc:
        return {'available': False, 'reason': f'LLM judge URL blocked by SSRF guard: {exc}'}

    contexts_block = '\n'.join(f'- {ctx[:800]}' for ctx in (retrieved_contexts or [])[:6]) or 'Not provided'
    prompt = (
        'You are a strict RAG evaluation judge. Return ONLY valid JSON with keys:\n'
        'correctness (0.0-1.0 or null if expected_answer missing), '
        'relevance (0.0-1.0), '
        'faithfulness (0.0-1.0 or null if retrieved_contexts missing), '
        'hallucination_detected (boolean), '
        'rationale (concise 1-2 sentences).\n\n'
        f'Question: {question}\n'
        f'Expected Answer: {expected_answer or "Not provided"}\n'
        f'Actual Answer: {actual_answer}\n'
        f'Retrieved Contexts:\n{contexts_block}\n'
    )

    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
    }
    payload = {
        'model': model,
        'temperature': 0,
        'messages': [
            {'role': 'system', 'content': 'Output strict JSON only without markdown fences.'},
            {'role': 'user', 'content': prompt},
        ],
    }

    try:
        with httpx.Client(timeout=timeout_seconds, follow_redirects=False) as client:
            resp = client.post(safe_url, headers=headers, json=payload)
        if resp.is_redirect:
            return {'available': False, 'reason': 'LLM judge returned an unsafe redirect.'}
        if resp.status_code >= 400:
            return {'available': False, 'reason': f'LLM judge HTTP {resp.status_code}.'}
        data = resp.json()
        raw_content = data['choices'][0]['message']['content']
        cleaned = re.sub(r'^```(?:json)?|```$', '', raw_content.strip(), flags=re.MULTILINE).strip()
        parsed = json.loads(cleaned)

        def _clamp(val):
            if val is None:
                return None
            return round(max(0.0, min(1.0, float(val))), 4)

        return {
            'available': True,
            'model': model,
            'correctness': _clamp(parsed.get('correctness')) if expected_answer else None,
            'relevance': _clamp(parsed.get('relevance')),
            'faithfulness': _clamp(parsed.get('faithfulness')) if retrieved_contexts else None,
            'hallucination_detected': bool(parsed.get('hallucination_detected', False)),
            'rationale': str(parsed.get('rationale', ''))[:500],
            'token_usage': data.get('usage'),
        }
    except Exception as exc:
        return {'available': False, 'reason': f'LLM judge error: {type(exc).__name__}'}
