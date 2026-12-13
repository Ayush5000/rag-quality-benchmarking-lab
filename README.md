# RAGLAB — RAG Quality & Benchmarking Lab

A full-stack **RAG Evaluation, External Chatbot Benchmarking, and Failure Analysis Platform** built with **React + Vite + Recharts** and **FastAPI + SQLAlchemy + Scikit-learn + ReportLab**.

Unlike simple document-upload demos, RAGLAB lets you connect **any accessible external RAG chatbot REST API** (with custom headers, auth, JSON request templates, and response field mappings) alongside a built-in local TF-IDF/extractive RAG baseline, test it interactively in a Playground, run repeatable benchmarks over CSV/JSON datasets, compare multiple RAG systems side-by-side, inspect categorized failures, and export CSV/JSON/PDF evaluation reports.

---

## Key Capabilities

1. **External RAG System Connector (`/integrations`)**
   - Connect any HTTP/HTTPS RAG endpoint (`POST` or `GET`) with Bearer token, API key header, custom headers, configurable JSON body templates (`{{query}}`, `{{session_id}}`, `{{top_k}}`), URL query parameter mapping, and dot/bracket JSON path extraction (`answer`, `data.reply`, `choices[0].message.content`, `contexts`, `sources`, `session_id`, `usage`).
   - Built-in **Test Connection** tool (draft or saved) with latency, HTTP status, extracted answer/contexts preview, and strict SSRF protection.
   - Integration credentials and LLM judge API keys are encrypted at rest with Fernet and never returned in plaintext to the frontend.

2. **Interactive RAG Playground (`/playground`)**
   - Multi-turn chat workbench supporting both connected external RAG systems and the built-in local RAG baseline.
   - Displays actual responses, HTTP status codes, latency, token usage, retrieved contexts, citations, raw JSON response preview, conversation session history, and one-click retry on failed requests.

3. **Dataset & Benchmark Management (`/datasets`, `/benchmarks`)**
   - Create datasets manually or import CSV/JSON files with row-level schema validation and detailed error reporting.
   - Define `question`, `expected_answer`, `reference_contexts`, `relevant_doc_ids`, and `relevant_chunk_ids`.
   - Execute repeatable benchmarks and re-run them as you iterate on your RAG pipeline.

4. **Mathematically Grounded Evaluation Engine (`/results`)**
   - **Answer Quality**: Answer correctness, semantic similarity (SentenceTransformer when enabled & locally available, otherwise deterministic word+char TF-IDF n-gram cosine similarity), answer relevance, completeness, context relevance, heuristic claim-grounding faithfulness, and hallucination risk flags.
   - **Retrieval Quality** (computed only when retrieved contexts/IDs and ground truth are available; cleanly marked `Unavailable` otherwise): `Precision@K`, `Recall@K`, `F1@K`, `MRR`, `MAP`, and `NDCG@K`.
   - **Performance & Cost**: Per-question latency, average/P50/P95 latency, success/error rate, token usage, and estimated USD cost (only when usage and pricing are available).
   - **Optional OpenAI-Compatible LLM Judge**: Stored separately from deterministic and heuristic scores; never required for core evaluation.

5. **Multi-System Comparison (`/comparison`)**
   - Run the same dataset across 2+ connected RAG systems and compare correctness, relevance, faithfulness, retrieval metrics, average/P95 latency, error rate, and cost via Recharts charts and comparison tables.

6. **Failure Analysis (`/failures`)**
   - Categorizes issues into `incorrect_answer`, `hallucinated_information`, `missing_information`, `irrelevant_context`, `retrieval_failure`, `unsupported_answer`, `citation_mismatch`, `api_timeout`, and `invalid_api_response` with explicit `deterministic`, `heuristic`, or `api_error` classification tags.

7. **Documents & Reporting (`/documents`, `/reports`, `/settings`)**
   - Upload PDF/TXT files to power the built-in local baseline and inspect chunk IDs.
   - Export Benchmark Reports as **CSV**, **Detailed JSON**, or **Formatted PDF**.

---

## Project Structure

```text
rag-quality-benchmarking-lab/
├── backend/
│   ├── app/
│   │   ├── config.py
│   │   ├── database.py           # SQLAlchemy (SQLite local + PostgreSQL) + additive migrations
│   │   ├── models.py             # 13 relational tables
│   │   ├── schemas.py            # Pydantic v2 request/response validation
│   │   ├── dependencies.py
│   │   ├── routers/              # auth, dashboard, documents, rag_systems, playground, datasets, benchmarks, failures, reports, settings
│   │   └── services/             # security/SSRF, external_connector, embeddings, evaluator, llm_judge, dataset_importer, benchmark_runner, report_generator
│   ├── tests/                    # Automated pytest suite
│   ├── main.py                   # FastAPI entrypoint
│   ├── mock_rag_api.py           # Sample mock RAG chatbot server (3 endpoint schemas)
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── context/
│   │   ├── layout/
│   │   ├── pages/                # All 11 functional application pages + AuthPage
│   │   ├── services/api.js
│   │   └── utils/format.js
│   ├── package.json
│   ├── vite.config.js
│   └── .env.example
└── docs/
    ├── API_DOCUMENTATION.md
    ├── sample_datasets/
    │   ├── ecommerce_rag_benchmark.json
    │   └── ecommerce_rag_benchmark.csv
    └── sample_documents/
        └── refund_policy.txt
```

---

## Windows Setup Instructions

### Prerequisites
- **Python 3.11 – 3.13** (`py -3.13 --version`)
- **Node.js 20+** and **npm** (`node --version`, `npm --version`)

### 1. Backend Setup (Terminal 1)

```powershell
cd path\to\rag-quality-benchmarking-lab\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
copy .env.example .env
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

> **Local Mock RAG Testing Note:** SSRF protection blocks `localhost` and private IPs by default. To test the bundled `mock_rag_api.py` on `http://127.0.0.1:8001` during local development, set `ALLOW_LOCAL_INTEGRATIONS=true` in `backend/.env` (only honored when `APP_ENV=development`; never enable in production).

### 2. Optional: Sample Mock RAG API (Terminal 2)

```powershell
cd path\to\rag-quality-benchmarking-lab\backend
.\venv\Scripts\Activate.ps1
uvicorn mock_rag_api:app --port 8001 --reload
```

Mock endpoints exposed:
- `POST http://127.0.0.1:8001/chat` — Standard JSON (`answer`, `contexts`, `sources`, `session_id`, `usage`)
- `POST http://127.0.0.1:8001/v2/ask` — Nested JSON (`data.reply`, `data.retrieved_chunks`, `meta.citations`)
- `POST http://127.0.0.1:8001/weak-bot/chat` — Intentionally flawed/hallucinating bot for comparison demos

### 3. Frontend Setup (Terminal 3)

```powershell
cd path\to\rag-quality-benchmarking-lab\frontend
copy .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173`, register an account (password >= 10 characters), and start benchmarking!

---

## Running Automated Tests

### Backend Tests
```powershell
cd backend
pytest -v tests
```

### Frontend Lint, Tests, and Production Build
```powershell
cd frontend
npm run lint
npm test
npm run build
```

---

## PostgreSQL & Production Deployment Notes

1. Set `APP_ENV=production`, a 32+ char `JWT_SECRET_KEY`, and a dedicated `CREDENTIAL_ENCRYPTION_KEY` (32-byte Fernet key).
2. Set `DATABASE_URL=postgresql+psycopg2://user:password@host:5432/raglab`.
3. Set explicit HTTPS origins in `CORS_ORIGINS`.
4. Keep `ALLOW_LOCAL_INTEGRATIONS=false` so SSRF guards strictly block all loopback, private, link-local, metadata, and redirect destinations.
5. Run behind HTTPS reverse proxy with centralized rate limiting and database backups.
