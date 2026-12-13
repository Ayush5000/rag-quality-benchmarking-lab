# ShopEase Store + Multi-Technique RAG Chatbots

A standalone **ShopEase Online Store** web app with an embedded **AI Support Chatbot** powered by **multiple similarity-sorting RAG chatbots** over the exact same **55-page ShopEase Store Policy Handbook** (`docs/sample_policies/ShopEase_Store_Policy_Handbook_55_Pages.pdf`).

## Chatbots & Similarity Techniques Included (Same Document, Different Ranking)

| Chatbot Endpoint | Similarity Sorting Technique | Description |
| --- | --- | --- |
| `POST /chat` | **TF-IDF Cosine** | Word `(1,2)`-gram TF-IDF vectorization + Cosine Similarity |
| `POST /bm25/chat` | **Okapi BM25** | Probabilistic term-frequency saturation & document length normalization (`k1=1.5, b=0.75`) |
| `POST /hybrid/chat` | **Hybrid Rerank** | Word TF-IDF (`0.50`) + Character 3–5gram TF-IDF (`0.30`) + Jaccard overlap (`0.20`) |
| `POST /mmr/chat` | **MMR Diverse** | Maximal Marginal Relevance (`lambda=0.70`) balancing relevance & chunk diversity |
| `POST /openai-rag/chat` | **MMR + OpenAI GPT** | MMR retrieval + OpenAI `gpt-4o-mini` generation (requires OpenAI key) |
| `POST /weak-bot/chat` | **Weak Baseline** | Deliberately hallucinating bot for RAGLAB Failure Analysis demos |

## Run Storefront + Chatbots

### 1. Chatbot Backend (Port 8001)
```powershell
cd shopease-rag-chatbot\backend
uvicorn chatbot_server:app --reload --port 8001
```

### 2. ShopEase Store Website Frontend (Port 5174)
```powershell
cd shopease-rag-chatbot\frontend
npm install
npm run dev
```
Open **http://localhost:5174** to browse the dummy ShopEase Store and switch between all similarity-sorting chatbots live, then register each endpoint URL inside **RAGLAB** (`http://localhost:5173`) to compare them head-to-head!
