# 🧪 RAG Quality & Benchmarking Lab

An Advanced AI Evaluation, Experimentation and Observability Platform for RAG applications.

> **Status:** Phase 1 (Foundation) — built, awaiting local test confirmation. See [CHECKLIST.md](CHECKLIST.md).

## What it does (planned)
- Build a RAG app (PDF/TXT → chunks → local embeddings → ChromaDB → LLM answers with citations)
- Manage an evaluation dataset (answerable + unanswerable questions, CSV import/export)
- Automatically measure Precision@K, Recall@K, MRR, correctness, faithfulness, citation accuracy
- Analyze failures, compare configurations, detect regressions
- Track latency, tokens and estimated cost
- Dashboards + PDF/CSV reports

## Design principles
- **Real metrics only.** No hardcoded scores.
- **Budget-safe.** Local embeddings, cached results, configurable low-cost model, API usage limit.
- **Retrieval metrics and citation checks are pure Python**, with no LLM calls.
- **AI-judge is optional** (OFF by default) and always labelled separately as an *estimate*.

## Tech stack
Python · Streamlit · ChromaDB · Sentence Transformers · SQLite · OpenAI API · Pandas · Plotly · Pytest

## Setup

```bash
git clone https://github.com/Ayush5000/rag-quality-benchmarking-lab.git
cd rag-quality-benchmarking-lab

python -m venv venv
# Windows PowerShell: venv\Scripts\Activate.ps1
# Mac/Linux:          source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env      # Windows: copy .env.example .env
# .env kholkar settings/API key dalo (key kabhi commit mat karo)
```

## Run

```bash
streamlit run app.py
```

## Test

```bash
pytest
```

## Project structure
See `CHECKLIST.md` for phase-wise plan. Code lives in `src/`, Streamlit pages in `pages/`, tests in `tests/`.

## Security
- `.env` is git-ignored. Only `.env.example` (no secrets) is committed.
- The app never displays the full API key.
