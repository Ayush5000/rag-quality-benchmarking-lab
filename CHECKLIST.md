# Feature Checklist

Legend: ⬜ Pending · 🟡 Built, testing · ✅ Tested & complete

## Phase 1: Foundation
- 🟡 Architecture finalized
- 🟡 Folder structure created
- 🟡 Virtual environment + dependencies
- 🟡 Streamlit skeleton (Home + 9 pages)
- 🟡 Config via .env with validation
- 🟡 SQLite init + health checks
- 🟡 pytest passing
- 🟡 GitHub integration (.env not tracked)

## 1. RAG Application: Phase 2–3
- ⬜ PDF / TXT upload
- ⬜ Text extraction + chunking
- ⬜ Local embeddings (Sentence Transformers)
- ⬜ ChromaDB
- ⬜ Top-K retrieval
- ⬜ LLM question answering
- ⬜ Answers with citations
- ⬜ Unanswerable question handling

## 2. Evaluation Dataset: Phase 4
- ⬜ Create / edit / delete questions
- ⬜ Expected answers + relevant sources
- ⬜ Answerable / unanswerable
- ⬜ Categories
- ⬜ CSV import / export

## 3. Evaluation Engine: Phase 5
- ⬜ Precision@K, Recall@K, MRR
- ⬜ Answer correctness
- ⬜ Context relevance
- ⬜ Faithfulness / groundedness
- ⬜ Citation accuracy
- ⬜ Pass / fail tracking
- ⬜ Measured vs AI-judge separation

## 4. Failure Analysis: Phase 6
- ⬜ Retrieval failures
- ⬜ Unsupported / incorrect answers
- ⬜ Missing / incorrect citations
- ⬜ Unanswered questions
- ⬜ Detail view + explanations

## 5. Experiment Studio: Phase 7
- ⬜ Chunk size comparison
- ⬜ Top-K comparison
- ⬜ Prompt comparison
- ⬜ RAG config comparison
- ⬜ Side-by-side results

## 6. Regression Testing: Phase 8
- ⬜ Saved runs
- ⬜ Run comparison
- ⬜ Improvement / degradation detection
- ⬜ Category-wise regression

## 7. Observability: Phase 9
- ⬜ Latency
- ⬜ Token usage
- ⬜ Cost estimate (configurable pricing)
- ⬜ API errors / failed requests
- ⬜ Historical run records

## 8. Dashboard & Reports: Phase 10
- ⬜ Overall dashboard
- ⬜ Metric-wise charts
- ⬜ Category-wise performance
- ⬜ Failed case analysis
- ⬜ Experiment charts
- ⬜ Run history
- ⬜ PDF + CSV export
- ⬜ Recommendations from real failures

## Budget Safety
- ⬜ API usage limit enforced
- ⬜ Response caching
- ⬜ AI judge optional (default OFF)
