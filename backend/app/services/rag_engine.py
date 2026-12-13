
from app.services.retrieval import retrieve_chunks


def generate_answer(query: str, chunks: list, top_k: int = 3, technique: str = 'tfidf_cosine'):
    results = retrieve_chunks(query, chunks, top_k=top_k, technique=technique)

    if not results:
        return {
            "answer": "I could not find relevant information in the uploaded documents.",
            "citations": [],
            "retrieved_context": []
        }

    # Extractive baseline: answer uses retrieved source sentences.
    sentences = []

    for result in results:
        for sentence in result["text"].replace("\n", " ").split("."):
            sentence = sentence.strip()
            if sentence and sentence not in sentences:
                sentences.append(sentence)

    answer = ". ".join(sentences[:5])

    if answer:
        answer += "."

    citations = [
        {
            "filename": item["filename"],
            "chunk_id": item["chunk_id"],
            "page_number": item.get("page_number"),
            "relevance_score": item["relevance_score"]
        }
        for item in results
    ]

    return {
        "answer": answer,
        "citations": citations,
        "retrieved_context": results
    }
