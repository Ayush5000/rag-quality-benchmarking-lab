from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = 'users'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str | None] = mapped_column(String(60), nullable=True, unique=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class UserSetting(Base):
    __tablename__ = 'user_settings'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False)
    llm_judge_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    llm_judge_base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    llm_judge_model: Mapped[str | None] = mapped_column(String(160), nullable=True)
    llm_judge_api_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_cost_per_1k: Mapped[float | None] = mapped_column(Float, nullable=True)
    output_cost_per_1k: Mapped[float | None] = mapped_column(Float, nullable=True)
    correctness_threshold: Mapped[float] = mapped_column(Float, default=0.6)
    faithfulness_threshold: Mapped[float] = mapped_column(Float, default=0.55)
    relevance_threshold: Mapped[float] = mapped_column(Float, default=0.45)
    smtp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    smtp_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_port: Mapped[int] = mapped_column(Integer, default=587)
    smtp_user: Mapped[str | None] = mapped_column(String(254), nullable=True)
    smtp_password_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    smtp_from: Mapped[str | None] = mapped_column(String(254), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class Document(Base):
    __tablename__ = 'documents'
    __table_args__ = (Index('idx_documents_user', 'user_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    characters_extracted: Mapped[int] = mapped_column(Integer, nullable=False)
    total_chunks: Mapped[int] = mapped_column(Integer, nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    chunks: Mapped[list['Chunk']] = relationship('Chunk', back_populates='document', cascade='all, delete-orphan')


class Chunk(Base):
    __tablename__ = 'chunks'
    __table_args__ = (Index('idx_chunks_document', 'document_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('documents.id', ondelete='CASCADE'), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)

    document: Mapped['Document'] = relationship('Document', back_populates='chunks')


class RagSystem(Base):
    __tablename__ = 'rag_systems'
    __table_args__ = (Index('idx_rag_systems_user', 'user_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    system_type: Mapped[str] = mapped_column(String(32), nullable=False, default='external_api')  # builtin_local | external_api
    retrieval_technique: Mapped[str] = mapped_column(String(64), default='tfidf_cosine')  # tfidf_cosine | bm25_okapi | hybrid_rerank | mmr_diverse
    endpoint_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    http_method: Mapped[str] = mapped_column(String(10), default='POST')
    auth_type: Mapped[str] = mapped_column(String(32), default='none')  # none | bearer | api_key_header | custom_header
    auth_header_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    encrypted_credentials: Mapped[str | None] = mapped_column(Text, nullable=True)
    headers_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_template_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    query_param_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    query_field: Mapped[str] = mapped_column(String(160), default='query')
    answer_field: Mapped[str] = mapped_column(String(256), default='answer')
    contexts_field: Mapped[str | None] = mapped_column(String(256), nullable=True)
    context_text_field: Mapped[str | None] = mapped_column(String(160), nullable=True)
    sources_field: Mapped[str | None] = mapped_column(String(256), nullable=True)
    session_id_field: Mapped[str | None] = mapped_column(String(256), nullable=True)
    token_usage_field: Mapped[str | None] = mapped_column(String(256), nullable=True)
    cost_field: Mapped[str | None] = mapped_column(String(256), nullable=True)
    timeout_seconds: Mapped[float] = mapped_column(Float, default=30.0)
    top_k_default: Mapped[int] = mapped_column(Integer, default=3)
    input_cost_per_1k: Mapped[float | None] = mapped_column(Float, nullable=True)
    output_cost_per_1k: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_test_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_test_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class PlaygroundSession(Base):
    __tablename__ = 'playground_sessions'
    __table_args__ = (Index('idx_pg_sessions_user', 'user_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    rag_system_id: Mapped[int | None] = mapped_column(ForeignKey('rag_systems.id', ondelete='SET NULL'), nullable=True)
    title: Mapped[str] = mapped_column(String(200), default='Playground Session')
    external_session_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class PlaygroundMessage(Base):
    __tablename__ = 'playground_messages'
    __table_args__ = (Index('idx_pg_msgs_session', 'session_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey('playground_sessions.id', ondelete='CASCADE'), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | error
    content: Mapped[str] = mapped_column(Text, nullable=False)
    contexts_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    citations_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_response_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_usage_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Dataset(Base):
    __tablename__ = 'datasets'
    __table_args__ = (Index('idx_datasets_user', 'user_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(20), default='manual')  # manual | csv | json
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    questions: Mapped[list['DatasetQuestion']] = relationship(
        'DatasetQuestion', back_populates='dataset', cascade='all, delete-orphan'
    )


class DatasetQuestion(Base):
    __tablename__ = 'dataset_questions'
    __table_args__ = (Index('idx_dataset_questions_ds', 'dataset_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey('datasets.id', ondelete='CASCADE'), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    expected_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_contexts_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    relevant_doc_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    relevant_chunk_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    row_index: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    dataset: Mapped['Dataset'] = relationship('Dataset', back_populates='questions')


class BenchmarkRun(Base):
    __tablename__ = 'benchmark_runs'
    __table_args__ = (Index('idx_benchmark_runs_user', 'user_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    rag_system_id: Mapped[int | None] = mapped_column(ForeignKey('rag_systems.id', ondelete='SET NULL'), nullable=True)
    dataset_id: Mapped[int | None] = mapped_column(ForeignKey('datasets.id', ondelete='SET NULL'), nullable=True)
    system_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    dataset_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default='completed')  # pending | running | completed | partial | failed
    total_questions: Mapped[int] = mapped_column(Integer, default=0)
    completed_questions: Mapped[int] = mapped_column(Integer, default=0)
    failed_questions: Mapped[int] = mapped_column(Integer, default=0)
    summary_metrics_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    methodology_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    llm_judge_used: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class QuestionResult(Base):
    __tablename__ = 'question_results'
    __table_args__ = (Index('idx_qresults_run', 'benchmark_run_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    benchmark_run_id: Mapped[int] = mapped_column(ForeignKey('benchmark_runs.id', ondelete='CASCADE'), nullable=False)
    dataset_question_id: Mapped[int | None] = mapped_column(ForeignKey('dataset_questions.id', ondelete='SET NULL'), nullable=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    expected_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    actual_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_contexts_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    citations_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_contexts_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    relevant_doc_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    relevant_chunk_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_usage_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    metrics_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_categories_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_reasons_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class FailureRecord(Base):
    __tablename__ = 'failure_records'
    __table_args__ = (
        Index('idx_failures_user', 'user_id'),
        Index('idx_failures_run', 'benchmark_run_id'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    benchmark_run_id: Mapped[int] = mapped_column(ForeignKey('benchmark_runs.id', ondelete='CASCADE'), nullable=False)
    question_result_id: Mapped[int] = mapped_column(ForeignKey('question_results.id', ondelete='CASCADE'), nullable=False)
    rag_system_id: Mapped[int | None] = mapped_column(ForeignKey('rag_systems.id', ondelete='SET NULL'), nullable=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default='medium')
    classification_method: Mapped[str] = mapped_column(String(32), default='heuristic')  # deterministic | heuristic | api_error | llm_judge
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class EvaluationRun(Base):
    __tablename__ = 'evaluation_runs'
    __table_args__ = (Index('idx_runs_user', 'user_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    system_name: Mapped[str] = mapped_column(String(200), nullable=False)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    metrics_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=True)
    rag_system_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expected_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_contexts_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Report(Base):
    __tablename__ = 'reports'
    __table_args__ = (Index('idx_reports_user', 'user_id'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    benchmark_run_id: Mapped[int | None] = mapped_column(ForeignKey('benchmark_runs.id', ondelete='SET NULL'), nullable=True)
    evaluation_run_id: Mapped[int | None] = mapped_column(ForeignKey('evaluation_runs.id', ondelete='SET NULL'), nullable=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    report_type: Mapped[str] = mapped_column(String(32), default='benchmark')
    format: Mapped[str] = mapped_column(String(16), default='json')
    snapshot_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
