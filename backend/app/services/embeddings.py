import logging
from functools import lru_cache
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app import config

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_sentence_transformer():
    if not config.ENABLE_SENTENCE_TRANSFORMERS:
        return None
    try:
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(config.EMBEDDING_MODEL, local_files_only=True)
    except Exception as exc:
        logger.info('SentenceTransformer unavailable (%s); using TF-IDF n-gram fallback.', exc)
        return None


def active_similarity_backend() -> str:
    return 'sentence_transformer' if _load_sentence_transformer() is not None else 'tfidf_ngram_cosine_fallback'


def compute_text_similarity(text_a: str, text_b: str) -> tuple[float, str]:
    """Compute similarity in [0, 1] and return (score, method_used)."""
    a = (text_a or '').strip()
    b = (text_b or '').strip()
    if not a or not b:
        return 0.0, active_similarity_backend()
    if a.lower() == b.lower():
        return 1.0, active_similarity_backend()

    model = _load_sentence_transformer()
    if model is not None:
        try:
            vectors = model.encode([a, b], normalize_embeddings=True)
            score = float(np.clip(np.dot(vectors[0], vectors[1]), 0.0, 1.0))
            return round(score, 4), 'sentence_transformer'
        except Exception:
            pass

    # Deterministic offline fallback: blend word (1,2)-gram and character wb (3,5)-gram TF-IDF cosine similarity.
    scores = []
    for analyzer, ngram_range, weight in [
        ('word', (1, 2), 0.65),
        ('char_wb', (3, 5), 0.35),
    ]:
        try:
            vec = TfidfVectorizer(lowercase=True, analyzer=analyzer, ngram_range=ngram_range)
            mat = vec.fit_transform([a, b])
            sim = float(cosine_similarity(mat[0:1], mat[1:2])[0, 0])
            scores.append((max(0.0, min(1.0, sim)), weight))
        except ValueError:
            scores.append((0.0, weight))

    blended = sum(val * wt for val, wt in scores) / sum(wt for _, wt in scores)
    return round(float(np.clip(blended, 0.0, 1.0)), 4), 'tfidf_ngram_cosine_fallback'


def compute_pairwise_max_similarity(query_text: str, candidates: list[str]) -> tuple[float, int | None, str]:
    """Return (max_similarity, best_index, method_used) across candidate strings."""
    if not query_text.strip() or not candidates:
        return 0.0, None, active_similarity_backend()

    best_score = -1.0
    best_idx = None
    method = active_similarity_backend()
    for idx, candidate in enumerate(candidates):
        if not candidate or not candidate.strip():
            continue
        score, method = compute_text_similarity(query_text, candidate)
        if score > best_score:
            best_score = score
            best_idx = idx

    if best_idx is None:
        return 0.0, None, method
    return round(max(0.0, best_score), 4), best_idx, method
