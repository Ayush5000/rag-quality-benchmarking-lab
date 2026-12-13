"""Standalone Multi-Domain External RAG APIs (Medical + FinTech Banking) for Live Integration Demos.

Run independently on port 8002 (NOT pre-connected to RAGLAB):
    cd external_demo_apis
    uvicorn multi_domain_rag_api:app --reload --port 8002

Three distinct integration methods & schemas (zero ShopEase):
1. POST /medical/ask
   - Auth: X-API-Key header (demo key: careplus-med-2026)
   - Request: {"query": "...", "session_id": "...", "top_k": 3}
   - Response: {"answer": ..., "contexts": [...], "sources": [...], "usage": {...}}
   - Technique: Okapi BM25 Medical Retriever

2. GET /medical/consult?q=<question>
   - Auth: None (open clinic triage endpoint)
   - Method: HTTP GET with query parameter `q`
   - Response: {"reply": ..., "evidence": [{"passage": "...", "doc": "...", "page_number": ...}], "citations": [...]}
   - Technique: Hybrid Word + Char N-gram (typo-tolerant clinical retrieval)

3. POST /banking/chat
   - Auth: Bearer token (demo token: fintrust-bank-2026)
   - Request: {"prompt": "...", "max_chunks": 3, "session_id": "..."}
   - Response: {"result": {"message": ..., "snippets": [...]}, "meta": {"refs": [...], "session": ...}, "usage": {...}}
   - Technique: MMR Diverse Banking & KYC Retriever
"""

import math
import re
from collections import Counter
from typing import Any

import numpy as np
from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

app = FastAPI(title='CarePlus Medical & FinTrust Banking External RAG APIs', version='1.0.0')

MEDICAL_API_KEY = 'careplus-med-2026'
BANKING_BEARER_TOKEN = 'fintrust-bank-2026'
_TOKEN_RE = re.compile(r'[a-z0-9]+')

MEDICAL_CHUNKS = [
    {
        'doc': 'CarePlus_Hospital_Clinical_Guide.pdf',
        'page_number': 3,
        'chunk_id': 0,
        'text': (
            'Emergency triage level-1 patients presenting with chest pain, severe shortness of breath, '
            'or acute stroke symptoms must be seen immediately within 0 minutes at CarePlus Emergency Bay. '
            'Standard outpatient walk-in wait time is 20 to 35 minutes.'
        ),
    },
    {
        'doc': 'CarePlus_Hospital_Clinical_Guide.pdf',
        'page_number': 7,
        'chunk_id': 1,
        'text': (
            'Fasting blood glucose and lipid profile pathology tests require 10 to 12 hours of overnight fasting '
            'with plain water permitted. Pathology lab sample collection runs daily from 6:30 AM to 11:30 AM.'
        ),
    },
    {
        'doc': 'CarePlus_Pharmacy_Protocol.pdf',
        'page_number': 2,
        'chunk_id': 2,
        'text': (
            'Schedule-H antibiotics and controlled pain medications cannot be dispensed without a signed '
            'digital or physical prescription dated within the last 30 days from a registered physician.'
        ),
    },
    {
        'doc': 'CarePlus_Pharmacy_Protocol.pdf',
        'page_number': 5,
        'chunk_id': 3,
        'text': (
            'Insulin pens and refrigerated vaccines must be dispensed in insulated cold-chain pouches maintained '
            'between 2°C and 8°C. Opened cold-chain biologics cannot be returned once they leave the pharmacy counter.'
        ),
    },
    {
        'doc': 'CarePlus_Telemedicine_Policy.pdf',
        'page_number': 4,
        'chunk_id': 4,
        'text': (
            'Video tele-consultations include one complimentary follow-up review within 7 days of the initial visit. '
            'Appointments cancelled at least 4 hours prior receive a full 100% refund to the original payment source.'
        ),
    },
    {
        'doc': 'CarePlus_Telemedicine_Policy.pdf',
        'page_number': 9,
        'chunk_id': 5,
        'text': (
            'Post-discharge electronic medical records (EMR) and MRI/CT imaging links are uploaded to the CarePlus '
            'Patient Portal within 24 hours of discharge and remain downloadable for 5 years.'
        ),
    },
]

BANKING_CHUNKS = [
    {
        'doc': 'FinTrust_KYC_and_Account_Policy.pdf',
        'page_number': 4,
        'chunk_id': 0,
        'text': (
            'Video-KYC account verification requires a valid PAN card, original Aadhaar or passport, and live GPS '
            'check within India. New savings accounts activate within 4 business hours after Video-KYC approval.'
        ),
    },
    {
        'doc': 'FinTrust_Loan_Underwriting_Manual.pdf',
        'page_number': 8,
        'chunk_id': 1,
        'text': (
            'Salaried applicants for FinTrust Personal Loans require a minimum credit score of 720 and net monthly '
            'income of Rs. 35,000. Pre-closure after 12 paid EMIs carries zero foreclosure penalty on floating-rate loans.'
        ),
    },
    {
        'doc': 'FinTrust_Dispute_and_Fraud_Policy.pdf',
        'page_number': 11,
        'chunk_id': 2,
        'text': (
            'Customers reporting unauthorized UPI or debit card transactions within 3 working days have zero liability '
            'once the temporary card block is placed via the 24x7 Fraud Helpline or mobile app.'
        ),
    },
    {
        'doc': 'FinTrust_Fixed_Deposit_Rules.pdf',
        'page_number': 6,
        'chunk_id': 3,
        'text': (
            'Senior citizens aged 60 and above receive an additional 0.50% annual interest bonus on domestic Fixed '
            'Deposits ranging from 1 year to 5 years. Premature FD withdrawal incurs a 1.0% interest rate penalty.'
        ),
    },
]


def _tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall((text or '').lower()) if t not in ENGLISH_STOP_WORDS and len(t) > 1]


def _retrieve_bm25(query: str, pool: list[dict], top_k: int = 3) -> list[dict]:
    docs = [c['text'] for c in pool]
    tokenized = [_tokenize(d) for d in docs]
    avgdl = sum(len(t) for t in tokenized) / max(len(tokenized), 1) or 1.0
    df: Counter[str] = Counter()
    tfs = []
    for toks in tokenized:
        cnt = Counter(toks)
        tfs.append(cnt)
        for term in cnt:
            df[term] += 1
    q_toks = _tokenize(query)
    n = len(pool)
    scores = np.zeros(n, dtype=float)
    k1, b = 1.5, 0.75
    for idx, cnt in enumerate(tfs):
        norm = k1 * (1.0 - b + b * (len(tokenized[idx]) / avgdl))
        total = 0.0
        for t in q_toks:
            f = cnt.get(t, 0)
            if f:
                idf = math.log(1.0 + (n - df[t] + 0.5) / (df[t] + 0.5))
                total += idf * ((f * (k1 + 1.0)) / (f + norm))
        scores[idx] = total
    mx = float(scores.max()) if n else 0.0
    if mx > 0:
        scores = scores / mx
    order = scores.argsort()[::-1][:top_k]
    return [{**pool[i], 'relevance_score': round(float(scores[i]), 4)} for i in order if scores[i] > 0]


def _retrieve_hybrid(query: str, pool: list[dict], top_k: int = 3) -> list[dict]:
    docs = [c['text'] for c in pool]
    w_vec = TfidfVectorizer(lowercase=True, stop_words='english', ngram_range=(1, 2))
    c_vec = TfidfVectorizer(lowercase=True, analyzer='char_wb', ngram_range=(3, 5))
    w_mat = w_vec.fit_transform(docs)
    w_sc = cosine_similarity(w_vec.transform([query]), w_mat).flatten()
    c_mat = c_vec.fit_transform(docs)
    c_sc = cosine_similarity(c_vec.transform([query]), c_mat).flatten()
    q_set = set(_tokenize(query))
    jacc = np.array([len(q_set & set(_tokenize(d))) / max(len(q_set | set(_tokenize(d))), 1) for d in docs])
    scores = 0.50 * w_sc + 0.30 * c_sc + 0.20 * jacc
    order = scores.argsort()[::-1][:top_k]
    return [{**pool[i], 'relevance_score': round(float(scores[i]), 4)} for i in order if scores[i] > 0]


def _retrieve_mmr(query: str, pool: list[dict], top_k: int = 3, lam: float = 0.65) -> list[dict]:
    docs = [c['text'] for c in pool]
    vec = TfidfVectorizer(lowercase=True, stop_words='english', ngram_range=(1, 2))
    mat = vec.fit_transform(docs)
    rel = cosine_similarity(vec.transform([query]), mat).flatten()
    remaining = [i for i, s in enumerate(rel) if s > 0]
    picked = []
    while remaining and len(picked) < top_k:
        best_i, best_val = None, -1e9
        for cand in remaining:
            div = float(cosine_similarity(mat[cand], mat[picked]).max()) if picked else 0.0
            val = lam * float(rel[cand]) - (1.0 - lam) * div
            if val > best_val:
                best_val, best_i = val, cand
        if best_i is None:
            break
        picked.append(best_i)
        remaining.remove(best_i)
    return [{**pool[i], 'relevance_score': round(float(rel[i]), 4)} for i in picked]


def _build_answer(hits: list[dict], domain_label: str) -> str:
    if not hits:
        return f'No matching record was found in the {domain_label} knowledge base.'
    sentences = []
    for h in hits:
        for s in h['text'].split('.'):
            s = s.strip()
            if s and s not in sentences:
                sentences.append(s)
    return '. '.join(sentences[:4]) + '.'


class MedicalAskRequest(BaseModel):
    query: str
    session_id: str | None = None
    top_k: int = 3


class BankingChatRequest(BaseModel):
    prompt: str | None = None
    query: str | None = None
    max_chunks: int = 3
    session_id: str | None = None


@app.get('/')
@app.get('/health')
def health():
    return {
        'status': 'healthy',
        'service': 'CarePlus Medical & FinTrust Banking External RAG Demos',
        'endpoints': [
            {'method': 'POST', 'path': '/medical/ask', 'auth': f'X-API-Key: {MEDICAL_API_KEY}'},
            {'method': 'GET', 'path': '/medical/consult?q=...', 'auth': 'none'},
            {'method': 'POST', 'path': '/banking/chat', 'auth': f'Bearer {BANKING_BEARER_TOKEN}'},
        ],
    }


@app.post('/medical/ask')
def medical_ask(payload: MedicalAskRequest, x_api_key: str | None = Header(default=None)):
    """Method 1: Standard POST JSON schema authenticated with X-API-Key header."""
    if x_api_key != MEDICAL_API_KEY:
        raise HTTPException(401, 'Invalid or missing X-API-Key header. Use: careplus-med-2026')
    q = (payload.query or '').strip()
    if not q:
        raise HTTPException(422, 'query cannot be blank')
    hits = _retrieve_bm25(q, MEDICAL_CHUNKS, top_k=payload.top_k)
    answer = _build_answer(hits, 'CarePlus Medical')
    return {
        'answer': answer,
        'contexts': [
            {
                'text': h['text'],
                'filename': h['doc'],
                'page_number': h['page_number'],
                'chunk_id': h['chunk_id'],
                'relevance_score': h['relevance_score'],
            }
            for h in hits
        ],
        'sources': [f"{h['doc']} (p.{h['page_number']})" for h in hits],
        'session_id': payload.session_id or 'med-sess-1',
        'usage': {
            'prompt_tokens': 80 + len(q.split()) * 2,
            'completion_tokens': len(answer.split()) * 2,
            'total_tokens': 80 + (len(q.split()) + len(answer.split())) * 2,
        },
    }


@app.get('/medical/consult')
def medical_consult(q: str = Query(..., min_length=1), top_k: int = Query(default=3, ge=1, le=5)):
    """Method 2: HTTP GET query-param endpoint with nested evidence[*].passage response schema."""
    hits = _retrieve_hybrid(q, MEDICAL_CHUNKS, top_k=top_k)
    reply = _build_answer(hits, 'CarePlus Telemedicine & Clinic')
    return {
        'reply': reply,
        'evidence': [
            {
                'passage': h['text'],
                'doc': h['doc'],
                'page_number': h['page_number'],
                'chunk_id': h['chunk_id'],
                'score': h['relevance_score'],
            }
            for h in hits
        ],
        'citations': [{'filename': h['doc'], 'page': h['page_number'], 'chunk_id': h['chunk_id']} for h in hits],
    }


@app.post('/banking/chat')
def banking_chat(payload: BankingChatRequest, authorization: str | None = Header(default=None)):
    """Method 3: Bearer-authenticated POST with nested dot-path schema (result.message / result.snippets / meta.refs)."""
    token = ''
    if authorization and authorization.lower().startswith('bearer '):
        token = authorization.split(' ', 1)[1].strip()
    if token != BANKING_BEARER_TOKEN:
        raise HTTPException(401, 'Invalid or missing Bearer token. Use: fintrust-bank-2026')
    q = (payload.prompt or payload.query or '').strip()
    if not q:
        raise HTTPException(422, 'prompt cannot be blank')
    hits = _retrieve_mmr(q, BANKING_CHUNKS, top_k=payload.max_chunks)
    msg = _build_answer(hits, 'FinTrust Banking')
    return {
        'result': {
            'message': msg,
            'snippets': [
                {
                    'text': h['text'],
                    'filename': h['doc'],
                    'page_number': h['page_number'],
                    'chunk_id': h['chunk_id'],
                    'relevance_score': h['relevance_score'],
                }
                for h in hits
            ],
        },
        'meta': {
            'refs': [f"{h['doc']} (p.{h['page_number']})" for h in hits],
            'session': payload.session_id or 'bank-sess-1',
        },
        'usage': {
            'prompt_tokens': 95 + len(q.split()) * 2,
            'completion_tokens': len(msg.split()) * 2,
            'total_tokens': 95 + (len(q.split()) + len(msg.split())) * 2,
        },
    }
