# Connecting a Real Production RAG Chatbot to RAGLAB

RAGLAB is designed to evaluate **any external RAG chatbot** that exposes an HTTP/HTTPS REST endpoint. You do not need to rewrite your chatbot or upload its documents into RAGLAB.

---

## How It Works (Architecture)

1. You register your RAG endpoint in **RAG Systems → Add External RAG**.
2. RAGLAB encrypts your API key / Bearer token at rest (Fernet) and validates the destination URL against SSRF attacks.
3. Whenever you test in **RAG Playground** or run a **Benchmark**, RAGLAB sends your configured JSON payload (substituting `{{query}}`, `{{session_id}}`, `{{top_k}}`) to your endpoint.
4. RAGLAB extracts the chatbot's answer, retrieved contexts (if exposed), citations/sources, and token usage using your configured JSON path expressions (`answer`, `data.reply`, `choices[0].message.content`, etc.).
5. If your production chatbot **does not return retrieved contexts** (only returns an `answer`), RAGLAB still evaluates Answer Correctness, Semantic Similarity, Answer Relevance, Completeness, Latency, and Errors against your dataset's `expected_answer` and `reference_contexts`, while honestly marking retrieval-specific metrics (`Precision@K`, `Recall@K`, `Faithfulness`) as `Unavailable`.

---

## Examples for Popular Real RAG Stacks

### 1. Custom FastAPI / LangChain / LlamaIndex RAG Service
Suppose your service accepts `POST https://rag.yourcompany.com/api/chat`:
```json
{ "question": "What is the refund period?", "session_id": "abc" }
```
and returns:
```json
{
  "response": "Customers can return items within 7 days.",
  "retrieved_docs": [{ "content": "Eligible products...", "source": "policy.pdf" }]
}
```
Configure in **RAG Systems → Advanced Request & Response Mapping**:
- **Request JSON Template:** `{"question": "{{query}}", "session_id": "{{session_id}}"}`
- **Answer Field Path:** `response`
- **Contexts Field Path:** `retrieved_docs`
- **Context Object Text Sub-field:** `content`
- **Sources Path:** `retrieved_docs[*].source`

### 2. OpenAI Chat Completions / Compatible Gateway (vLLM, Groq, Together, Azure OpenAI)
- Click the **OpenAI Chat Schema** preset in RAG Systems.
- **Endpoint URL:** `https://api.openai.com/v1/chat/completions` (or your proxy URL)
- **Auth Type:** `Bearer Token` → Paste your OpenAI key (`sk-...`).
- **Answer Field Path:** `choices[0].message.content`

### 3. Flowise / Dify / n8n Chatbot Webhook
- Paste the public HTTPS webhook URL.
- Set **Auth Type** (`Bearer Token` or `API Key Header` like `X-API-Key`).
- Map the JSON field containing the bot reply (e.g., `text` or `answer` or `outputs.answer`).

---

## Using Your OpenAI Key in RAGLAB

1. **Optional LLM-as-a-Judge (Settings page):**
   - Go to **Settings → Optional OpenAI-Compatible LLM Judge**.
   - Enable the toggle, keep Base URL `https://api.openai.com/v1`, Model `gpt-4o-mini`, paste your OpenAI key, save, and click **Test Judge**.
   - Every benchmark run will now include both deterministic/heuristic scores AND GPT-4o-mini judge scores + written rationale.
2. **Real OpenAI ShopEase RAG Demo (`mock_rag_api.py`):**
   - In **RAG Systems → Add External RAG**, click the **Mock OpenAI RAG (`/openai-rag/chat`)** preset, choose **Bearer Token**, and paste your OpenAI key.
   - Now you can benchmark a real GPT-4o-mini RAG pipeline head-to-head against the extractive RAG and Weak Bot in **System Comparison**!
