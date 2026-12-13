
from app.services.retrieval import retrieve_chunks

sample_chunks = [
    {
        "chunk_id": 0,
        "text": "Customers can request a refund within 7 days of delivery. Products must be unused and in original packaging.",
        "word_count": 18
    },
    {
        "chunk_id": 1,
        "text": "Approved refunds are processed within 5 to 7 business days to the original payment method.",
        "word_count": 15
    },
    {
        "chunk_id": 2,
        "text": "Gift cards are non-refundable. Products damaged due to customer misuse are not eligible for refunds.",
        "word_count": 15
    }
]

query = "How many days does a customer have to request a refund?"

results = retrieve_chunks(query, sample_chunks, top_k=3)

print("\nQuery:", query)
print("\nRetrieved Results:")

for result in results:
    print("\nChunk ID:", result["chunk_id"])
    print("Relevance Score:", result["relevance_score"])
    print("Text:", result["text"])
