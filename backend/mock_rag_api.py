"""Sample Mock External RAG API for local testing and college/product demos.

Run locally on Windows (from backend/ folder):
    uvicorn mock_rag_api:app --reload --port 8001

Endpoints exposed:
1. POST /chat            -> Standard RAG schema {"answer", "contexts", "sources", "session_id", "usage"}
2. POST /openai-rag/chat -> Optional real OpenAI GPT RAG (uses Bearer API key header or OPENAI_API_KEY env var)
"""

import os
import time
from typing import Any
import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

app = FastAPI(title='ShopEase Sample RAG Chatbot API', version='2.0.0')

KNOWLEDGE_BASE = [
    {
        'doc_id': 'refund_policy.pdf',
        'chunk_id': 0,
        'text': 'Customers can request a refund within 7 days of delivery. Products must be unused and in original packaging. Damaged or defective products are eligible for a refund.',
    },
    {
        'doc_id': 'refund_policy.pdf',
        'chunk_id': 1,
        'text': 'Approved refunds are processed within 5 to 7 business days to the original payment method. Cash on Delivery orders are refunded through bank transfer.',
    },
    {
        'doc_id': 'refund_policy.pdf',
        'chunk_id': 2,
        'text': 'Gift cards are non-refundable. Products damaged due to customer misuse are not eligible for refunds.',
    },
    {
        'doc_id': 'shipping_and_delivery.txt',
        'chunk_id': 0,
        'text': 'Standard shipping takes 3 to 5 business days across domestic zones and is free on orders above $50. For orders under $50, standard domestic shipping costs a flat $4.99 fee. Express shipping delivers within 24 to 48 hours for an extra $12 fee.',
    },
    {
        'doc_id': 'shipping_and_delivery.txt',
        'chunk_id': 1,
        'text': 'International shipping is available to 35 countries and takes 7 to 14 business days. Customs duties and import taxes are calculated at checkout.',
    },
    {
        'doc_id': 'shipping_and_delivery.txt',
        'chunk_id': 2,
        'text': 'Once an order ships, customers receive a tracking link via email and SMS within 2 hours and can track shipment status under My Orders using their order ID.',
    },
    {
        'doc_id': 'orders_and_payments.txt',
        'chunk_id': 0,
        'text': 'ShopEase accepts Visa, Mastercard, RuPay, UPI, NetBanking, PayPal, and Cash on Delivery (COD). Cash on Delivery is available only for orders up to $200.',
    },
    {
        'doc_id': 'orders_and_payments.txt',
        'chunk_id': 1,
        'text': 'Customers can cancel an order free of charge before it has been dispatched from the warehouse. Once dispatched, orders cannot be cancelled directly and must go through the 7-day return process after delivery.',
    },
    {
        'doc_id': 'orders_and_payments.txt',
        'chunk_id': 2,
        'text': 'Only one promo code can be applied per order at checkout. GST and VAT tax invoices are attached to the order confirmation email and downloadable from My Orders.',
    },
    {
        'doc_id': 'warranty_and_exchanges.txt',
        'chunk_id': 0,
        'text': 'Electronics purchased on ShopEase carry a 1-year manufacturer warranty from the invoice date. Accessories such as cables and phone cases carry a 90-day limited warranty.',
    },
    {
        'doc_id': 'warranty_and_exchanges.txt',
        'chunk_id': 1,
        'text': 'Apparel and footwear can be exchanged for a different size or color within 10 days of delivery at no extra shipping cost. Replacement items ship once the courier scans the returned package.',
    },
    {
        'doc_id': 'warranty_and_exchanges.txt',
        'chunk_id': 2,
        'text': 'If a customer receives a damaged, defective, or wrong item, they should upload a photo in My Orders within 48 hours of delivery for a free priority replacement.',
    },
    {
        'doc_id': 'account_and_support.txt',
        'chunk_id': 0,
        'text': 'Registered customers earn 5 ShopEase Points for every $1 spent. 100 ShopEase Points can be redeemed for a $1 discount at checkout, and points expire after 12 months of account inactivity.',
    },
    {
        'doc_id': 'account_and_support.txt',
        'chunk_id': 1,
        'text': 'Customers can reset a forgotten password from the Sign In page using the email verification link valid for 15 minutes. Two-factor authentication (2FA) can be enabled under Account Security settings.',
    },
    {
        'doc_id': 'account_and_support.txt',
        'chunk_id': 2,
        'text': 'Live chat and email support (support@shopease.example) are available Monday to Saturday from 9:00 AM to 9:00 PM IST. Standard email tickets receive a first response within 12 hours. Customers must provide their order ID when requesting a refund.',
    },
]

SESSIONS: dict[str, list[str]] = {}
GREETINGS = {'hi', 'hello', 'hey', 'hii', 'namaste', 'good morning', 'good evening', 'help'}


class ChatRequest(BaseModel):
    query: str | None = None
    question: str | None = None
    session_id: str | None = None
    top_k: int = 3


def _is_greeting(query: str) -> bool:
    cleaned = query.strip('!.?, ').lower()
    return cleaned in GREETINGS


def _retrieve(query: str, top_k: int = 3) -> list[dict]:
    docs = [item['text'] for item in KNOWLEDGE_BASE]
    vec = TfidfVectorizer(lowercase=True, stop_words='english', ngram_range=(1, 2))
    mat = vec.fit_transform(docs)
    q_vec = vec.transform([query])
    scores = cosine_similarity(q_vec, mat).flatten()
    ranked = scores.argsort()[::-1][:top_k]
    return [KNOWLEDGE_BASE[idx] for idx in ranked if scores[idx] > 0.02]


def _synthesize(query: str, hits: list[dict]) -> str:
    if _is_greeting(query):
        return (
            'Hello! Welcome to ShopEase Assistant. Ask me anything about refunds, shipping, '
            'Cash on Delivery, order cancellations, warranty, exchanges, loyalty points, or support.'
        )
    if not hits:
        return (
            'I could not find specific details for that in ShopEase policies. Please contact '
            'support@shopease.example (Mon–Sat, 9 AM–9 PM IST) with your order ID.'
        )
    return hits[0]['text']


@app.get('/health')
def health():
    return {'status': 'ok', 'service': 'shopease-mock-rag-api', 'indexed_chunks': len(KNOWLEDGE_BASE)}


@app.post('/chat')
def chat_standard(payload: ChatRequest, authorization: str | None = Header(default=None)):
    if authorization and authorization == 'Bearer invalid-token':
        raise HTTPException(401, 'Invalid bearer token')

    q = (payload.query or payload.question or '').strip()
    if not q:
        raise HTTPException(422, 'query is required')

    sid = payload.session_id or f'mock-sess-{int(time.time())}'
    SESSIONS.setdefault(sid, []).append(q)

    hits = [] if _is_greeting(q) else _retrieve(q, payload.top_k)
    answer = _synthesize(q, hits)
    return {
        'answer': answer,
        'contexts': [h['text'] for h in hits],
        'sources': list(dict.fromkeys(h['doc_id'] for h in hits)),
        'session_id': sid,
        'usage': {
            'prompt_tokens': 110 + len(q.split()) * 2,
            'completion_tokens': len(answer.split()) * 2,
            'total_tokens': 110 + (len(q.split()) + len(answer.split())) * 2,
        },
    }


@app.post('/openai-rag/chat')
def chat_openai_rag(payload: ChatRequest, authorization: str | None = Header(default=None)):
    """Real OpenAI GPT RAG over ShopEase knowledge base.

    Pass your OpenAI key via Bearer Token in RAG Systems or set OPENAI_API_KEY in backend/.env.
    """
    q = (payload.query or payload.question or '').strip()
    if not q:
        raise HTTPException(422, 'query is required')

    api_key = ''
    if authorization and authorization.lower().startswith('bearer '):
        api_key = authorization.split(' ', 1)[1].strip()
    if not api_key:
        api_key = os.getenv('OPENAI_API_KEY', '').strip()
    if not api_key:
        raise HTTPException(
            401,
            'Provide your OpenAI API key as Bearer token in RAG Systems (or OPENAI_API_KEY env var).',
        )

    hits = _retrieve(q, payload.top_k)
    context_block = '\n'.join(f"[{h['doc_id']}#{h['chunk_id']}] {h['text']}" for h in hits) or 'No matching context.'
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
                            'You are the ShopEase customer support assistant. Answer concisely using ONLY '
                            'the provided context. If the context does not contain the answer, say so clearly.'
                        ),
                    },
                    {'role': 'user', 'content': f'Context:\n{context_block}\n\nQuestion: {q}'},
                ],
            },
        )
    if resp.status_code >= 400:
        raise HTTPException(resp.status_code, f'OpenAI API error: {resp.text[:300]}')

    data = resp.json()
    answer = data['choices'][0]['message']['content'].strip()
    return {
        'answer': answer,
        'contexts': [h['text'] for h in hits],
        'sources': list(dict.fromkeys(h['doc_id'] for h in hits)),
        'session_id': payload.session_id or 'openai-rag-sess',
        'usage': data.get('usage'),
    }
