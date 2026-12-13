import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

APP_ENV = os.getenv('APP_ENV', 'development').lower()

_raw_secret = os.getenv('JWT_SECRET_KEY', '')
if not _raw_secret:
    if APP_ENV == 'production':
        raise RuntimeError('JWT_SECRET_KEY must be set in production.')
    SECRET_KEY = 'dev-only-' + secrets.token_urlsafe(40)
elif len(_raw_secret) < 32 or (APP_ENV == 'production' and _raw_secret.startswith('replace-with-')):
    raise RuntimeError('JWT_SECRET_KEY must be at least 32 characters and must not be the example value.')
else:
    SECRET_KEY = _raw_secret

CREDENTIAL_ENCRYPTION_KEY = os.getenv('CREDENTIAL_ENCRYPTION_KEY', '').strip()
if APP_ENV == 'production' and not CREDENTIAL_ENCRYPTION_KEY:
    raise RuntimeError('CREDENTIAL_ENCRYPTION_KEY must be set in production.')

TOKEN_TTL_HOURS = int(os.getenv('TOKEN_TTL_HOURS', '12'))
if TOKEN_TTL_HOURS < 1 or TOKEN_TTL_HOURS > 24:
    raise RuntimeError('TOKEN_TTL_HOURS must be between 1 and 24.')

MAX_UPLOAD_BYTES = int(os.getenv('MAX_UPLOAD_BYTES', str(10 * 1024 * 1024)))
MAX_DATASET_BYTES = int(os.getenv('MAX_DATASET_BYTES', str(5 * 1024 * 1024)))

def _normalize_origin(raw: str) -> str:
    origin = raw.strip().rstrip('/')
    if origin and origin != '*' and '://' not in origin and '.' in origin:
        return f'https://{origin}'
    return origin


_raw_cors = os.getenv('CORS_ORIGINS', '').strip()
if not _raw_cors:
    _render_url = os.getenv('RENDER_EXTERNAL_URL', '').strip()
    if APP_ENV == 'production' and _render_url:
        _raw_cors = _render_url
    else:
        _raw_cors = 'http://localhost:5173,http://127.0.0.1:5173'

ALLOWED_ORIGINS = [
    _normalize_origin(x)
    for x in _raw_cors.split(',')
    if x.strip()
]
if APP_ENV == 'production' and (
    not ALLOWED_ORIGINS
    or '*' in ALLOWED_ORIGINS
    or any(not origin.startswith('https://') for origin in ALLOWED_ORIGINS)
):
    raise RuntimeError('Production CORS_ORIGINS must contain only explicit HTTPS origins.')

# SSRF guard: localhost & private networks are ALWAYS blocked by default.
# Only in explicit development mode with ALLOW_LOCAL_INTEGRATIONS=true are loopback addresses
# on non-privileged ports allowed so developers can test the bundled sample mock RAG API locally.
ALLOW_LOCAL_INTEGRATIONS = (
    APP_ENV != 'production'
    and os.getenv('ALLOW_LOCAL_INTEGRATIONS', 'false').strip().lower() == 'true'
)

EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', 'all-MiniLM-L6-v2').strip()
ENABLE_SENTENCE_TRANSFORMERS = os.getenv('ENABLE_SENTENCE_TRANSFORMERS', 'false').strip().lower() == 'true'
