def split_into_chunks(text: str, chunk_size: int = 500, overlap: int = 50, page_number: int | None = None):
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
            "page_number": page_number,
            "text": chunk_text,
            "word_count": len(chunk_text.split()),
        })

        chunk_index += 1
        start += step

    return chunks


def split_into_chunks_with_pages(pages: list[dict], chunk_size: int = 500, overlap: int = 50):
    """Chunk page-extracted documents page-by-page so each chunk retains its exact PDF page_number."""
    all_chunks = []
    next_id = 0
    for page in pages:
        page_num = page.get("page_number")
        page_text = page.get("text") or ""
        if not page_text.strip():
            continue
        sub_chunks = split_into_chunks(page_text, chunk_size=chunk_size, overlap=overlap, page_number=page_num)
        for item in sub_chunks:
            all_chunks.append({
                "chunk_id": next_id,
                "page_number": page_num,
                "text": item["text"],
                "word_count": item["word_count"],
            })
            next_id += 1
    return all_chunks
