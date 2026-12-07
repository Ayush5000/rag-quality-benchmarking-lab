
def split_into_chunks(text: str, chunk_size: int = 500, overlap: int = 50):
    if chunk_size <= 0:
        raise ValueError("Chunk size must be positive.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Overlap must be smaller than chunk size.")

    words = text.split()
    chunks = []

    start = 0
    chunk_index = 0
    step = chunk_size - overlap

    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunk_text = " ".join(words[start:end])

        chunks.append({
            "chunk_id": chunk_index,
            "text": chunk_text,
            "word_count": len(chunk_text.split())
        })

        chunk_index += 1
        start += step

    return chunks
