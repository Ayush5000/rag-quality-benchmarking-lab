from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.database import initialize_database
from app.routers import (
    auth_router,
    benchmarks_router,
    dashboard_router,
    datasets_router,
    documents_router,
    failures_router,
    playground_router,
    rag_systems_router,
    reports_router,
    settings_router,
)


@asynccontextmanager
async def lifespan(_application: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title='RAG Quality & Benchmarking Lab',
    version='4.0.0',
    description='Full-stack RAG evaluation, external chatbot benchmarking, failure analysis, and reporting API.',
    lifespan=lifespan,
    docs_url='/docs' if config.APP_ENV != 'production' else None,
    redoc_url=None,
    openapi_url='/openapi.json' if config.APP_ENV != 'production' else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
    allow_headers=['Authorization', 'Content-Type'],
)


@app.middleware('http')
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'DENY')
    response.headers.setdefault('Referrer-Policy', 'no-referrer')
    if request.url.path.startswith(('/auth/', '/settings', '/rag-systems')):
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
        response.headers['Pragma'] = 'no-cache'
    return response


@app.get('/api/status')
def api_status():
    return {'status': 'success', 'version': '4.0.0', 'environment': config.APP_ENV}


@app.get('/health')
def health():
    return {'status': 'healthy'}


app.include_router(auth_router.router)
app.include_router(dashboard_router.router)
app.include_router(documents_router.router)
app.include_router(rag_systems_router.router)
app.include_router(playground_router.router)
app.include_router(datasets_router.router)
app.include_router(benchmarks_router.router)
app.include_router(failures_router.router)
app.include_router(reports_router.router)
app.include_router(settings_router.router)

FRONTEND_DIST_DIR = (Path(__file__).resolve().parents[1] / 'frontend' / 'dist').resolve()
_API_PREFIXES = (
    'auth/', 'dashboard', 'documents', 'rag', 'retrieve', 'evaluate',
    'experiments', 'reports', 'rag-systems', 'playground', 'datasets',
    'benchmarks', 'failures', 'settings', 'database', 'health', 'api/', 'docs', 'openapi.json',
)

if (FRONTEND_DIST_DIR / 'assets').is_dir():
    app.mount('/assets', StaticFiles(directory=str(FRONTEND_DIST_DIR / 'assets')), name='frontend-assets')


@app.get('/')
def home():
    index_file = FRONTEND_DIST_DIR / 'index.html'
    if index_file.is_file():
        return FileResponse(index_file)
    return {'status': 'success', 'version': '4.0.0', 'environment': config.APP_ENV}


@app.get('/{full_path:path}', include_in_schema=False)
def spa_fallback(full_path: str):
    if any(full_path == p.rstrip('/') or full_path.startswith(p) for p in _API_PREFIXES):
        raise HTTPException(status_code=404, detail='Not Found')
    index_file = FRONTEND_DIST_DIR / 'index.html'
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail='Frontend build not found')
    candidate = (FRONTEND_DIST_DIR / full_path).resolve()
    if candidate.is_relative_to(FRONTEND_DIST_DIR) and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(index_file)
