
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def retrieve_chunks(query: str, chunks: list, top_k: int = 3):
    """
    Retrieve the most relevant chunks for a user query
    using TF-IDF and cosine similarity.
    """

    if not query.strip():
        raise ValueError("Query cannot be empty.")

    if not chunks:
        return []

    documents = [chunk["text"] for chunk in chunks]

    vectorizer = TfidfVectorizer(
        lowercase=True,
        stop_words="english"
    )

    tfidf_matrix = vectorizer.fit_transform(documents)
    query_vector = vectorizer.transform([query])

    scores = cosine_similarity(
        query_vector,
        tfidf_matrix
    ).flatten()

    ranked_indices = scores.argsort()[::-1][:top_k]

    results = []

    for index in ranked_indices:
        if scores[index] <= 0:
            continue

        results.append({
            "filename": chunks[index].get("filename"),
            "chunk_id": chunks[index]["chunk_id"],
            "text": chunks[index]["text"],
            "word_count": chunks[index]["word_count"],
            "relevance_score": round(float(scores[index]), 4)
        })

    return results
