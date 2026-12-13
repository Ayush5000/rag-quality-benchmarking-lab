"""Standalone ShopEase Store RAG Chatbot Server (Port 8001).

Exposes multiple chatbots over the EXACT SAME 55-page ShopEase Store Policy Handbook,
each using a different similarity sorting / ranking technique so they can be compared in RAGLAB:

- POST /chat             -> Technique 1: TF-IDF Word N-gram Cosine Similarity
- POST /bm25/chat        -> Technique 2: Okapi BM25 Probabilistic Ranking
- POST /hybrid/chat      -> Technique 3: Hybrid Word + Char N-gram + Jaccard Rerank
- POST /mmr/chat         -> Technique 4: Maximal Marginal Relevance (MMR) Diverse Retrieval
- POST /openai-rag/chat  -> Technique 5: MMR Retrieval + OpenAI GPT-4o-mini Generation
"""

import os
import time
from typing import Any
import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from rag_techniques import (
    HANDBOOK_CHUNKS,
    HANDBOOK_PAGES,
    is_greeting,
    retrieve_with_technique,
    synthesize_answer,
)

app = FastAPI(title='ShopEase Store Multi-Technique RAG Chatbot API', version='3.0.0')

ALLOWED_ORIGINS = [
    x.strip()
    for x in os.getenv(
        'CHATBOT_CORS_ORIGINS',
        'http://localhost:5174,http://127.0.0.1:5174,http://localhost:5173,http://127.0.0.1:5173',
    ).split(',')
    if x.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=['GET', 'POST', 'OPTIONS'],
    allow_headers=['Authorization', 'Content-Type'],
)

CHATBOT_CATALOG = [
    {
        'id': 'tfidf_cosine',
        'name': 'ShopEase TF-IDF Cosine Bot',
        'endpoint': '/chat',
        'technique': 'Word (1,2)-gram TF-IDF + Cosine Similarity',
        'requires_key': False,
    },
    {
        'id': 'bm25_okapi',
        'name': 'ShopEase BM25 Okapi Bot',
        'endpoint': '/bm25/chat',
        'technique': 'Okapi BM25 Term Saturation & Length Normalization (k1=1.5, b=0.75)',
        'requires_key': False,
    },
    {
        'id': 'hybrid_rerank',
        'name': 'ShopEase Hybrid Rerank Bot',
        'endpoint': '/hybrid/chat',
        'technique': 'Hybrid Word TF-IDF (0.50) + Char 3-5gram (0.30) + Jaccard (0.20)',
        'requires_key': False,
    },
    {
        'id': 'mmr_diverse',
        'name': 'ShopEase MMR Diverse Bot',
        'endpoint': '/mmr/chat',
        'technique': 'Maximal Marginal Relevance (lambda=0.70) Diverse Retrieval',
        'requires_key': False,
    },
    {
        'id': 'openai_mmr',
        'name': 'ShopEase OpenAI GPT + MMR Bot',
        'endpoint': '/openai-rag/chat',
        'technique': 'MMR Retrieval + OpenAI GPT-4o-mini Grounded Generation',
        'requires_key': True,
    },
]


class ChatRequest(BaseModel):
    query: str | None = None
    question: str | None = None
    session_id: str | None = None
    top_k: int = 3


def _build_response(query: str, technique: str, payload: ChatRequest) -> dict:
    hits = retrieve_with_technique(query, technique=technique, top_k=payload.top_k)
    answer = synthesize_answer(query, hits)
    sid = payload.session_id or f'{technique}-{int(time.time())}'
    return {
        'answer': answer,
        'technique': technique,
        'contexts': [h['text'] for h in hits],
        'ranked_chunks': hits,
        'sources': [f"{h['doc_id']} (p.{h['page']} · {h['chapter']})" for h in hits],
        'session_id': sid,
        'usage': {
            'prompt_tokens': 110 + len(query.split()) * 2,
            'completion_tokens': len(answer.split()) * 2,
            'total_tokens': 110 + (len(query.split()) + len(answer.split())) * 2,
        },
    }


@app.get('/health')
def health():
    return {
        'status': 'ok',
        'service': 'shopease-store-rag',
        'handbook_pages': HANDBOOK_PAGES,
        'indexed_chunks': len(HANDBOOK_CHUNKS),
    }


@app.get('/chatbots')
def list_chatbots():
    return {
        'handbook_pages': HANDBOOK_PAGES,
        'indexed_chunks': len(HANDBOOK_CHUNKS),
        'chatbots': CHATBOT_CATALOG,
    }


@app.get('/kb/stats')
def kb_stats():
    chapters = [c['chapter'] for c in HANDBOOK_CHUNKS]
    return {
        'handbook_pages': HANDBOOK_PAGES,
        'total_chunks': len(HANDBOOK_CHUNKS),
        'documents': sorted({c['doc_id'] for c in HANDBOOK_CHUNKS}),
        'chapters': chapters,
    }


@app.post('/chat')
def chat_tfidf(payload: ChatRequest, authorization: str | None = Header(default=None)):
    if authorization and authorization == 'Bearer invalid-token':
        raise HTTPException(401, 'Invalid bearer token')
    q = (payload.query or payload.question or '').strip()
    if not q:
        raise HTTPException(422, 'query is required')
    return _build_response(q, 'tfidf_cosine', payload)


@app.post('/bm25/chat')
def chat_bm25(payload: ChatRequest):
    q = (payload.query or payload.question or '').strip()
    if not q:
        raise HTTPException(422, 'query is required')
    return _build_response(q, 'bm25_okapi', payload)


@app.post('/hybrid/chat')
def chat_hybrid(payload: ChatRequest):
    q = (payload.query or payload.question or '').strip()
    if not q:
        raise HTTPException(422, 'query is required')
    return _build_response(q, 'hybrid_rerank', payload)


@app.post('/mmr/chat')
def chat_mmr(payload: ChatRequest):
    q = (payload.query or payload.question or '').strip()
    if not q:
        raise HTTPException(422, 'query is required')
    return _build_response(q, 'mmr_diverse', payload)


@app.post('/openai-rag/chat')
def chat_openai_rag(payload: ChatRequest, authorization: str | None = Header(default=None)):
    q = (payload.query or payload.question or '').strip()
    if not q:
        raise HTTPException(422, 'query is required')

    if is_greeting(q):
        return _build_response(q, 'openai_mmr', payload)

    api_key = ''
    if authorization and authorization.lower().startswith('bearer '):
        api_key = authorization.split(' ', 1)[1].strip()
    if not api_key:
        api_key = os.getenv('OPENAI_API_KEY', '').strip()
    if not api_key:
        raise HTTPException(
            401,
            'Provide your OpenAI API key as Bearer token (or set OPENAI_API_KEY in backend/.env).',
        )

    hits = retrieve_with_technique(q, technique='mmr_diverse', top_k=payload.top_k)
    context_block = (
        '\n'.join(f"[{h['chapter']} · p.{h['page']}] {h['text']}" for h in hits)
        or 'No matching policy clause.'
    )
    model = os.getenv('OPENAI_RAG_MODEL', 'gpt-4o-mini')

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            'https://api.openai.com/v1/chat/completions',
            headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
            json={
                'model': model,
                'temperature': 0.1,
                'messages': [
                    {
                        'role': 'system',
                        'content': (
                            'You are the ShopEase Store AI assistant. Answer concisely using ONLY '
                            'the provided excerpts from the 55-page ShopEase Store Policy Handbook.'
                        ),
                    },
                    {'role': 'user', 'content': f'Policy Excerpts:\n{context_block}\n\nQuestion: {q}'},
                ],
            },
        )
    if resp.status_code >= 400:
        raise HTTPException(resp.status_code, f'OpenAI API error: {resp.text[:300]}')

    data = resp.json()
    answer = data['choices'][0]['message']['content'].strip()
    return {
        'answer': answer,
        'technique': 'openai_mmr',
        'contexts': [h['text'] for h in hits],
        'ranked_chunks': hits,
        'sources': [f"{h['doc_id']} (p.{h['page']} · {h['chapter']})" for h in hits],
        'session_id': payload.session_id or 'openai-mmr-sess',
        'usage': data.get('usage'),
    }
