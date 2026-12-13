import json
import re
from typing import Any
from pydantic import BaseModel, Field, field_validator


USERNAME_RE = re.compile(r'^[A-Za-z0-9_.-]{3,60}$')


def _normalize_username(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        raise ValueError('Username cannot be blank.')
    if not USERNAME_RE.fullmatch(cleaned):
        raise ValueError('Username must be 3-60 characters using only letters, numbers, underscores, dots, or hyphens.')
    return cleaned


class AuthRequest(BaseModel):
    username: str | None = Field(default=None, max_length=60)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)

    @field_validator('username')
    @classmethod
    def validate_username(cls, value: str | None):
        return _normalize_username(value)

    @field_validator('email')
    @classmethod
    def validate_email(cls, value: str):
        value = value.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
            raise ValueError('Enter a valid email address.')
        return value


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator('email')
    @classmethod
    def validate_login_identifier(cls, value: str):
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError('Enter your username or email address.')
        return cleaned


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    filename: str | None = Field(default=None, max_length=255)
    top_k: int = Field(default=3, ge=1, le=10)

    @field_validator('query')
    @classmethod
    def clean_query(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError('Query cannot be blank.')
        return value


class EvaluationRequest(QueryRequest):
    relevant_chunk_ids: list[int] = Field(default_factory=list, max_length=1000)
    expected_answer: str | None = Field(default=None, max_length=4000)


class RagSystemPayload(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    system_type: str = Field(default='external_api')  # external_api | builtin_local
    retrieval_technique: str = Field(default='tfidf_cosine', max_length=64)
    endpoint_url: str | None = Field(default=None, max_length=2048)
    http_method: str = Field(default='POST')
    auth_type: str = Field(default='none')  # none | bearer | api_key_header | custom_header
    auth_header_name: str | None = Field(default=None, max_length=120)
    api_key: str | None = Field(default=None, max_length=2048)
    headers: dict[str, str] = Field(default_factory=dict)
    request_template: Any | None = Field(default=None)
    query_param_name: str | None = Field(default=None, max_length=120)
    query_field: str = Field(default='query', min_length=1, max_length=160)
    answer_field: str = Field(default='answer', min_length=1, max_length=256)
    contexts_field: str | None = Field(default='contexts', max_length=256)
    context_text_field: str | None = Field(default=None, max_length=160)
    sources_field: str | None = Field(default='sources', max_length=256)
    session_id_field: str | None = Field(default='session_id', max_length=256)
    token_usage_field: str | None = Field(default='usage', max_length=256)
    cost_field: str | None = Field(default=None, max_length=256)
    timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    top_k_default: int = Field(default=3, ge=1, le=20)
    input_cost_per_1k: float | None = Field(default=None, ge=0.0, le=1000.0)
    output_cost_per_1k: float | None = Field(default=None, ge=0.0, le=1000.0)

    @field_validator('system_type')
    @classmethod
    def check_system_type(cls, value: str):
        if value not in {'external_api', 'builtin_local'}:
            raise ValueError('system_type must be external_api or builtin_local.')
        return value

    @field_validator('retrieval_technique')
    @classmethod
    def check_retrieval_technique(cls, value: str):
        allowed = {'tfidf_cosine', 'bm25_okapi', 'hybrid_rerank', 'mmr_diverse'}
        if value not in allowed:
            raise ValueError(f'retrieval_technique must be one of: {", ".join(sorted(allowed))}.')
        return value

    @field_validator('http_method')
    @classmethod
    def check_method(cls, value: str):
        up = value.upper()
        if up not in {'POST', 'GET', 'LOCAL'}:
            raise ValueError('http_method must be POST or GET.')
        return up

    @field_validator('auth_type')
    @classmethod
    def check_auth_type(cls, value: str):
        low = value.lower()
        if low not in {'none', 'bearer', 'api_key_header', 'custom_header'}:
            raise ValueError('Invalid auth_type.')
        return low

    @field_validator('request_template')
    @classmethod
    def check_template(cls, value: Any):
        if value is None or value == '':
            return None
        if isinstance(value, str):
            try:
                return json.loads(value)
            except ValueError as exc:
                raise ValueError('request_template must be valid JSON.') from exc
        if not isinstance(value, (dict, list)):
            raise ValueError('request_template must be a JSON object.')
        return value


class TestConnectionRequest(BaseModel):
    test_query: str = Field(default='What is your refund period?', min_length=1, max_length=1000)


class PlaygroundSessionCreate(BaseModel):
    rag_system_id: int | None = None
    title: str = Field(default='Playground Session', min_length=1, max_length=200)
    external_session_id: str | None = Field(default=None, max_length=200)


class PlaygroundQueryRequest(BaseModel):
    rag_system_id: int | None = None
    session_id: int | None = None
    external_session_id: str | None = Field(default=None, max_length=200)
    query: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(default=3, ge=1, le=20)
    filename: str | None = Field(default=None, max_length=255)

    @field_validator('query')
    @classmethod
    def clean_pg_query(cls, value: str):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError('Query cannot be blank.')
        return cleaned


class DatasetCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class DatasetQuestionPayload(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    expected_answer: str | None = Field(default=None, max_length=8000)
    reference_contexts: list[str] = Field(default_factory=list, max_length=50)
    relevant_doc_ids: list[str] = Field(default_factory=list, max_length=100)
    relevant_chunk_ids: list[int] = Field(default_factory=list, max_length=200)

    @field_validator('question')
    @classmethod
    def clean_q(cls, value: str):
        v = value.strip()
        if not v:
            raise ValueError('Question cannot be empty.')
        return v


class BenchmarkRunCreate(BaseModel):
    rag_system_id: int
    dataset_id: int
    top_k: int | None = Field(default=None, ge=1, le=20)
    use_llm_judge: bool = False


class BenchmarkCompareCreate(BaseModel):
    rag_system_ids: list[int] = Field(min_length=2, max_length=10)
    dataset_id: int
    top_k: int | None = Field(default=None, ge=1, le=20)
    use_llm_judge: bool = False


class UserSettingsPayload(BaseModel):
    username: str | None = Field(default=None, max_length=60)
    full_name: str | None = Field(default=None, max_length=120)

    @field_validator('username')
    @classmethod
    def validate_settings_username(cls, value: str | None):
        return _normalize_username(value)
    llm_judge_enabled: bool = False
    llm_judge_base_url: str | None = Field(default=None, max_length=512)
    llm_judge_model: str | None = Field(default=None, max_length=160)
    llm_judge_api_key: str | None = Field(default=None, max_length=2048)
    clear_llm_judge_api_key: bool = False
    input_cost_per_1k: float | None = Field(default=None, ge=0.0, le=1000.0)
    output_cost_per_1k: float | None = Field(default=None, ge=0.0, le=1000.0)
    correctness_threshold: float = Field(default=0.60, ge=0.0, le=1.0)
    faithfulness_threshold: float = Field(default=0.55, ge=0.0, le=1.0)
    relevance_threshold: float = Field(default=0.45, ge=0.0, le=1.0)
    smtp_enabled: bool = False
    smtp_host: str | None = Field(default=None, max_length=255)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str | None = Field(default=None, max_length=254)
    smtp_password: str | None = Field(default=None, max_length=512)
    clear_smtp_password: bool = False
    smtp_from: str | None = Field(default=None, max_length=254)
