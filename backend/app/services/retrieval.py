import math
import re
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

_TOKEN_RE = re.compile(r'[a-z0-9]+')
SUPPORTED_TECHNIQUES = ('tfidf_cosine', 'bm25_okapi', 'hybrid_rerank', 'mmr_diverse')


def _tokenize(text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall((text or '').lower()) if tok not in ENGLISH_STOP_WORDS and len(tok) > 1]


def _tfidf_scores(query: str, documents: list[str]) -> np.ndarray:
    try:
        vectorizer = TfidfVectorizer(lowercase=True, stop_words='english')
        matrix = vectorizer.fit_transform(documents)
        query_vector = vectorizer.transform([query])
        return cosine_similarity(query_vector, matrix).flatten()
    except ValueError:
        return np.zeros(len(documents), dtype=float)


def _bm25_scores(query: str, documents: list[str], k1: float = 1.5, b: float = 0.75) -> np.ndarray:
    doc_tokens = [_tokenize(doc) for doc in documents]
    n_docs = len(doc_tokens)
    if n_docs == 0:
        return np.zeros(0, dtype=float)
    avgdl = sum(len(toks) for toks in doc_tokens) / max(n_docs, 1) or 1.0

    df: Counter[str] = Counter()
    doc_tf: list[Counter[str]] = []
    for toks in doc_tokens:
        counts = Counter(toks)
        doc_tf.append(counts)
        for term in counts:
            df[term] += 1

    q_tokens = _tokenize(query)
    if not q_tokens:
        return np.zeros(n_docs, dtype=float)

    scores = np.zeros(n_docs, dtype=float)
    for idx, counts in enumerate(doc_tf):
        dl = len(doc_tokens[idx])
        norm = k1 * (1.0 - b + b * (dl / avgdl))
        total = 0.0
        for term in q_tokens:
            freq = counts.get(term, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            total += idf * ((freq * (k1 + 1.0)) / (freq + norm))
        scores[idx] = total

    max_score = float(scores.max()) if n_docs else 0.0
    if max_score > 0:
        scores = scores / max_score
    return scores


def _hybrid_scores(query: str, documents: list[str]) -> np.ndarray:
    try:
        word_vec = TfidfVectorizer(lowercase=True, stop_words='english', ngram_range=(1, 2))
        w_mat = word_vec.fit_transform(documents)
        w_scores = cosine_similarity(word_vec.transform([query]), w_mat).flatten()
    except ValueError:
        w_scores = np.zeros(len(documents), dtype=float)

    try:
        char_vec = TfidfVectorizer(lowercase=True, analyzer='char_wb', ngram_range=(3, 5))
        c_mat = char_vec.fit_transform(documents)
        c_scores = cosine_similarity(char_vec.transform([query]), c_mat).flatten()
    except ValueError:
        c_scores = np.zeros(len(documents), dtype=float)

    q_set = set(_tokenize(query))
    q_clean = re.sub(r'\s+', ' ', (query or '').lower()).strip()
    jaccard = np.zeros(len(documents), dtype=float)
    phrase = np.zeros(len(documents), dtype=float)
    for idx, doc in enumerate(documents):
        d_set = set(_tokenize(doc))
        if q_set and d_set:
            jaccard[idx] = len(q_set & d_set) / len(q_set | d_set)
        if q_clean and q_clean in doc.lower():
            phrase[idx] = 1.0

    return 0.45 * w_scores + 0.25 * c_scores + 0.20 * jaccard + 0.10 * phrase


def _mmr_ranked_indices(query: str, documents: list[str], top_k: int, lam: float = 0.65) -> list[tuple[int, float]]:
    base_scores = _hybrid_scores(query, documents)
    try:
        vec = TfidfVectorizer(lowercase=True, stop_words='english')
        doc_matrix = vec.fit_transform(documents)
    except ValueError:
        doc_matrix = None

    candidates = [idx for idx, score in enumerate(base_scores) if score > 0]
    if not candidates:
        return []

    selected: list[tuple[int, float]] = []
    selected_indices: list[int] = []
    remaining = list(candidates)

    while remaining and len(selected) < top_k:
        best_idx = None
        best_mmr = -1e9
        for cand in remaining:
            rel = float(base_scores[cand])
            max_sim = 0.0
            if selected_indices and doc_matrix is not None:
                sims = cosine_similarity(doc_matrix[cand], doc_matrix[selected_indices]).flatten()
                max_sim = float(sims.max()) if len(sims) else 0.0
            mmr = lam * rel - (1.0 - lam) * max_sim
            if mmr > best_mmr:
                best_mmr = mmr
                best_idx = cand
        if best_idx is None:
            break
        selected.append((best_idx, float(base_scores[best_idx])))
        selected_indices.append(best_idx)
        remaining.remove(best_idx)

    return selected


def retrieve_chunks(query: str, chunks: list, top_k: int = 3, technique: str = 'tfidf_cosine'):
    if not query or not query.strip():
        raise ValueError('Query cannot be empty.')

    if not chunks:
        return []

    documents = [chunk['text'] for chunk in chunks]
    tech = (technique or 'tfidf_cosine').strip().lower()

    if tech == 'mmr_diverse':
        picked = _mmr_ranked_indices(query, documents, top_k=top_k)
    else:
        if tech == 'bm25_okapi':
            scores = _bm25_scores(query, documents)
        elif tech == 'hybrid_rerank':
            scores = _hybrid_scores(query, documents)
        else:
            scores = _tfidf_scores(query, documents)
        ranked = scores.argsort()[::-1][:top_k]
        picked = [(int(index), float(scores[index])) for index in ranked if scores[index] > 0]

    results = []
    for index, score in picked:
        chunk = chunks[index]
        results.append({
            'filename': chunk.get('filename', 'document'),
            'chunk_id': chunk['chunk_id'],
            'page_number': chunk.get('page_number'),
            'text': chunk['text'],
            'word_count': chunk.get('word_count', len(chunk['text'].split())),
            'relevance_score': round(float(score), 4),
        })

    return results
