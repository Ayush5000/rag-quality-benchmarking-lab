from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import RagSystem, User
from app.services.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> dict:
    if not credentials:
        raise HTTPException(
            status_code=401,
            detail='Sign in is required.',
            headers={'WWW-Authenticate': 'Bearer'},
        )
    claims = decode_access_token(credentials.credentials)
    user = db.query(User).filter(User.id == int(claims['sub'])).first()
    if not user:
        raise HTTPException(status_code=401, detail='Account no longer exists.')
    return {
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'full_name': user.full_name,
        'created_at': user.created_at.isoformat() if user.created_at else None,
    }


BUILTIN_RAG_PROFILES = (
    (
        'tfidf_cosine',
        'Built-in Local RAG (TF-IDF Cosine)',
        'Local TF-IDF + cosine similarity retriever with extractive baseline over uploaded documents.',
    ),
    (
        'bm25_okapi',
        'Built-in Local RAG (BM25 Okapi)',
        'Okapi BM25 term-saturation and document-length normalized retriever over uploaded documents.',
    ),
    (
        'hybrid_rerank',
        'Built-in Local RAG (Hybrid Word+Char+Jaccard)',
        'Hybrid retriever blending word TF-IDF, typo-tolerant character n-grams, token Jaccard, and phrase bonus.',
    ),
    (
        'mmr_diverse',
        'Built-in Local RAG (MMR Diverse)',
        'Maximal Marginal Relevance retriever balancing query relevance with section diversity across chunks.',
    ),
)


def ensure_builtin_rag_system(db: Session, user_id: int) -> RagSystem:
    existing_rows = (
        db.query(RagSystem)
        .filter(RagSystem.user_id == user_id, RagSystem.system_type == 'builtin_local')
        .order_by(RagSystem.id.asc())
        .all()
    )
    by_technique = {}
    for row in existing_rows:
        tech = row.retrieval_technique or 'tfidf_cosine'
        if tech not in by_technique:
            by_technique[tech] = row

    created_default = None
    for tech, name, description in BUILTIN_RAG_PROFILES:
        if tech in by_technique:
            continue
        builtin = RagSystem(
            user_id=user_id,
            name=name,
            description=description,
            system_type='builtin_local',
            retrieval_technique=tech,
            endpoint_url=None,
            http_method='LOCAL',
            auth_type='none',
            query_field='query',
            answer_field='answer',
            contexts_field='retrieved_context',
            sources_field='citations',
            timeout_seconds=30.0,
            top_k_default=3,
            last_test_status='healthy',
        )
        db.add(builtin)
        db.flush()
        by_technique[tech] = builtin
        if tech == 'tfidf_cosine':
            created_default = builtin

    return by_technique.get('tfidf_cosine') or created_default or existing_rows[0]
