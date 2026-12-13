# RAGLAB API Documentation

Base URL (local): `http://127.0.0.1:8000`
Authentication: Bearer JWT (`Authorization: Bearer <access_token>`) on all routes except `/`, `/health`, `/auth/register`, and `/auth/login`.

## Authentication
- `POST /auth/register` — Create user account (`email`, `password` >= 10 chars, optional `full_name`). Automatically provisions a Built-in Local RAG system.
- `POST /auth/login` — Authenticate and receive JWT bearer token.
- `GET /auth/me` — Return current authenticated user profile.

## RAG Systems / External Integrations
- `GET /rag-systems` — List user's RAG systems (credentials masked; never returned in plaintext).
- `POST /rag-systems` — Create external RAG integration (`name`, `endpoint_url`, `http_method`, `auth_type`, `auth_header_name`, `api_key`, `headers`, `request_template`, `query_param_name`, `answer_field`, `contexts_field`, `context_text_field`, `sources_field`, `session_id_field`, `token_usage_field`, `cost_field`, `timeout_seconds`, `top_k_default`, pricing).
- `PUT /rag-systems/{id}` — Update integration config.
- `DELETE /rag-systems/{id}` — Delete external integration.
- `POST /rag-systems/{id}/test` — Execute live connection test against saved integration with SSRF checks.
- `POST /rag-systems/test-draft` — Test unsaved integration configuration before saving.

## RAG Playground
- `GET /playground/sessions` — List user's chat sessions.
- `POST /playground/sessions` — Create a new session.
- `GET /playground/sessions/{id}/messages` — Retrieve full message history for a session.
- `DELETE /playground/sessions/{id}` — Delete session.
- `POST /playground/query` — Send a question to a selected RAG system (`rag_system_id`, `session_id`, `external_session_id`, `query`, `top_k`, `filename`).

## Datasets
- `GET /datasets` — List datasets with question counts.
- `POST /datasets` — Create empty dataset.
- `GET /datasets/{id}` — Get dataset metadata and all questions.
- `DELETE /datasets/{id}` — Delete dataset.
- `POST /datasets/{id}/questions` — Add question manually (`question`, `expected_answer`, `reference_contexts`, `relevant_doc_ids`, `relevant_chunk_ids`).
- `DELETE /datasets/{id}/questions/{qid}` — Delete question.
- `POST /datasets/import` — Multipart upload of `.csv` or `.json` file with row-level validation report.

## Benchmarks & System Comparison
- `GET /benchmarks` — List benchmark runs (filterable by `dataset_id`, `rag_system_id`).
- `POST /benchmarks/run` — Execute benchmark run (`rag_system_id`, `dataset_id`, `top_k`, `use_llm_judge`).
- `POST /benchmarks/compare` — Execute same dataset against `rag_system_ids` (2+ systems) and return comparison runs.
- `GET /benchmarks/comparison` — Retrieve latest run per system for a dataset or explicit `run_ids`.
- `GET /benchmarks/{id}` — Retrieve full run summary, per-question results, and methodology.
- `DELETE /benchmarks/{id}` — Delete benchmark run.

## Failure Analysis, Reports, Documents & Settings
- `GET /failures` — Filter failure records (`category`, `severity`, `classification_method`, `rag_system_id`, `benchmark_run_id`).
- `GET /reports` — List benchmark runs and report export history.
- `GET /reports/benchmark/{id}/json` — Download detailed JSON benchmark report.
- `GET /reports/benchmark/{id}/csv` — Download CSV question-level report.
- `GET /reports/benchmark/{id}/pdf` — Download formatted PDF evaluation report.
- `GET /documents`, `POST /documents/extract`, `GET /documents/{id}/chunks`, `DELETE /documents/{id}` — Local knowledge base management.
- `GET /settings`, `PUT /settings`, `POST /settings/test-judge`, `GET /methodology`, `GET /security/status` — User settings, optional LLM judge, and methodology disclosure.
