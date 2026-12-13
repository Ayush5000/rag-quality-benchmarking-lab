"""Multiple similarity-sorting RAG retrieval techniques over the 55-page ShopEase Policy Handbook.

Techniques implemented on the exact same document chunks:
1. tfidf_cosine  : Word (1,2)-gram TF-IDF + Cosine Similarity
2. bm25_okapi    : Okapi BM25 probabilistic lexical ranking (k1=1.5, b=0.75)
3. hybrid_rerank : Word TF-IDF (0.50) + Char n-gram TF-IDF (0.30) + Jaccard overlap (0.20)
4. mmr_diverse   : Maximal Marginal Relevance (lambda=0.70) for diverse multi-section retrieval
"""

import math
import re
from pathlib import Path
import numpy as np
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

HANDBOOK_PDF = (
    Path(__file__).resolve().parents[2]
    / 'docs'
    / 'sample_policies'
    / 'ShopEase_Store_Policy_Handbook_55_Pages.pdf'
)
HANDBOOK_TXT = (
    Path(__file__).resolve().parents[2]
    / 'docs'
    / 'sample_policies'
    / 'ShopEase_Store_Policy_Handbook_55_Pages.txt'
)

GREETINGS = {'hi', 'hello', 'hey', 'hii', 'namaste', 'good morning', 'good evening', 'help'}
STOPWORDS = {
    'the', 'a', 'an', 'is', 'are', 'was', 'were', 'in', 'on', 'at', 'to', 'for', 'of',
    'with', 'by', 'from', 'as', 'and', 'or', 'but', 'that', 'this', 'can', 'do', 'does',
    'what', 'when', 'where', 'which', 'how', 'why', 'my', 'your', 'i', 'me', 'we',
}


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or '').lower()) if t not in STOPWORDS and len(t) > 1]


def load_handbook_chunks() -> tuple[list[dict], int]:
    """Load and index the 55-page ShopEase Store Policy Handbook PDF into chapter/page chunks."""
    chunks: list[dict] = []
    page_count = 0

    if HANDBOOK_PDF.exists():
        reader = PdfReader(str(HANDBOOK_PDF))
        page_count = len(reader.pages)
        for p_idx, page in enumerate(reader.pages, start=1):
            raw = (page.extract_text() or '').strip()
            if not raw or p_idx == 1:
                continue
            # Keep only the primary Official Store Policy Rules chapter pages (exclude FAQ/Audit overflow pages)
            if 'Official Store Policy Rules' not in raw:
                continue
            lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
            chapter_title = lines[0] if lines else f'Page {p_idx}'
            # Extract bullet policy sentences cleanly (drop boilerplate footer note)
            policy_lines = []
            for ln in lines[1:]:
                if ln in {'Official Store Policy Rules', 'Operational Compliance & Verification Notes'}:
                    continue
                if ln.startswith('Under ') and 'ShopEase storefront support bots' in ln:
                    continue
                policy_lines.append(ln.lstrip('• ').strip())
            clean_text = ' '.join(policy_lines).strip()
            if clean_text:
                chunks.append({
                    'doc_id': HANDBOOK_PDF.name,
                    'chunk_id': len(chunks),
                    'page': p_idx,
                    'chapter': chapter_title,
                    'text': clean_text,
                })

    if not chunks and HANDBOOK_TXT.exists():
        raw_txt = HANDBOOK_TXT.read_text(encoding='utf-8')
        sections = [s.strip() for s in raw_txt.split('\n## ') if s.strip()]
        for idx, sec in enumerate(sections):
            lines = [ln.strip().lstrip('- ').strip() for ln in sec.splitlines() if ln.strip() and not ln.startswith('# ')]
            title = sec.splitlines()[0].lstrip('# ').strip()
            body = ' '.join(lines[1:] if len(lines) > 1 else lines)
            if body:
                chunks.append({
                    'doc_id': HANDBOOK_TXT.name,
                    'chunk_id': idx,
                    'page': idx + 1,
                    'chapter': title,
                    'text': body,
                })
        page_count = len(chunks)

    return chunks, page_count


HANDBOOK_CHUNKS, HANDBOOK_PAGES = load_handbook_chunks()
_DOCS = [c['text'] for c in HANDBOOK_CHUNKS]

# Precompute matrices for speed
_WORD_VEC = TfidfVectorizer(lowercase=True, stop_words='english', ngram_range=(1, 2))
_WORD_MAT = _WORD_VEC.fit_transform(_DOCS) if _DOCS else None

_CHAR_VEC = TfidfVectorizer(lowercase=True, analyzer='char_wb', ngram_range=(3, 5))
_CHAR_MAT = _CHAR_VEC.fit_transform(_DOCS) if _DOCS else None

# Precompute BM25 Okapi stats
_DOC_TOKENS = [_tokenize(d) for d in _DOCS]
_AVG_DL = (sum(len(t) for t in _DOC_TOKENS) / len(_DOC_TOKENS)) if _DOC_TOKENS else 1.0
_DF: dict[str, int] = {}
for _toks in _DOC_TOKENS:
    for _t in set(_toks):
        _DF[_t] = _DF.get(_t, 0) + 1


def is_greeting(query: str) -> bool:
    return query.strip('!.?, ').lower() in GREETINGS


def _tfidf_scores(query: str) -> np.ndarray:
    if _WORD_MAT is None:
        return np.array([])
    qv = _WORD_VEC.transform([query])
    return cosine_similarity(qv, _WORD_MAT).flatten()


def _bm25_scores(query: str, k1: float = 1.5, b: float = 0.75) -> np.ndarray:
    n_docs = len(_DOC_TOKENS)
    if n_docs == 0:
        return np.array([])
    q_toks = _tokenize(query)
    scores = np.zeros(n_docs, dtype=float)
    for term in q_toks:
        df = _DF.get(term, 0)
        if df == 0:
            continue
        idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
        for i, d_toks in enumerate(_DOC_TOKENS):
            tf = d_toks.count(term)
            if tf == 0:
                continue
            dl = len(d_toks)
            denom = tf + k1 * (1.0 - b + b * (dl / _AVG_DL))
            scores[i] += idf * ((tf * (k1 + 1.0)) / denom)
    # Normalize to [0, 1] for display comparability
    max_s = float(scores.max()) if scores.size else 0.0
    if max_s > 0:
        scores = scores / max_s
    return scores


def _hybrid_scores(query: str) -> np.ndarray:
    if _WORD_MAT is None or _CHAR_MAT is None:
        return np.array([])
    w_scores = _tfidf_scores(query)
    c_scores = cosine_similarity(_CHAR_VEC.transform([query]), _CHAR_MAT).flatten()
    q_set = set(_tokenize(query))
    j_scores = np.array([
        (len(q_set & set(dt)) / len(q_set | set(dt))) if (q_set | set(dt)) else 0.0
        for dt in _DOC_TOKENS
    ])
    return 0.50 * w_scores + 0.30 * c_scores + 0.20 * j_scores


def retrieve_with_technique(query: str, technique: str = 'tfidf_cosine', top_k: int = 3) -> list[dict]:
    if not HANDBOOK_CHUNKS or is_greeting(query):
        return []

    k = max(1, min(10, top_k))
    if technique == 'bm25_okapi':
        scores = _bm25_scores(query)
        ranked = scores.argsort()[::-1][:k]
    elif technique == 'hybrid_rerank':
        scores = _hybrid_scores(query)
        ranked = scores.argsort()[::-1][:k]
    elif technique == 'mmr_diverse':
        rel_scores = _tfidf_scores(query)
        if rel_scores.size == 0:
            return []
        doc_sims = cosine_similarity(_WORD_MAT, _WORD_MAT)
        lam = 0.70
        selected: list[int] = []
        candidates = [i for i in rel_scores.argsort()[::-1] if rel_scores[i] > 0.01][:12]
        while candidates and len(selected) < k:
            best_idx = None
            best_mmr = -1e9
            for idx in candidates:
                redundancy = max((doc_sims[idx, s] for s in selected), default=0.0)
                mmr_score = lam * float(rel_scores[idx]) - (1.0 - lam) * float(redundancy)
                if mmr_score > best_mmr:
                    best_mmr = mmr_score
                    best_idx = idx
            if best_idx is None:
                break
            selected.append(best_idx)
            candidates.remove(best_idx)
        scores = rel_scores
        ranked = selected
    else:
        technique = 'tfidf_cosine'
        scores = _tfidf_scores(query)
        ranked = scores.argsort()[::-1][:k]

    results: list[dict] = []
    for idx in ranked:
        sc = float(scores[idx])
        if sc <= 0.01:
            continue
        c = HANDBOOK_CHUNKS[int(idx)]
        results.append({
            **c,
            'similarity_score': round(sc, 4),
            'technique': technique,
        })
    return results


def synthesize_answer(query: str, hits: list[dict]) -> str:
    if is_greeting(query):
        return (
            'Welcome to ShopEase Store! Ask me anything from our 55-page Store Policy Handbook — '
            'refunds, shipping, Cash on Delivery, cancellations, warranty, exchanges, loyalty points, or support.'
        )
    if not hits:
        return (
            'I could not find a matching policy clause in the ShopEase 55-page handbook. '
            'Please contact support@shopease.example (Mon–Sat, 9 AM–9 PM IST).'
        )
    return hits[0]['text']
