import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user, ensure_builtin_rag_system
from app.models import User, UserSetting
from app.schemas import AuthRequest, LoginRequest
from app.services.email_notifier import send_login_notification
from app.services.security import (
    clear_rate_limit,
    create_access_token,
    decrypt_secret_str,
    enforce_rate_limit,
    hash_password,
    verify_password,
)

router = APIRouter(prefix='/auth', tags=['Authentication'])


@router.post('/register', status_code=201)
def register(payload: AuthRequest, request: Request, db: Session = Depends(get_db)):
    remote = request.client.host if request.client else 'unknown'
    enforce_rate_limit(f'register:{remote}', max_attempts=10, window_seconds=600)
    if len(payload.password) < 10:
        raise HTTPException(422, 'Password must contain at least 10 characters.')

    if payload.username:
        existing_uname = db.query(User).filter(func.lower(User.username) == payload.username.lower()).first()
        if existing_uname:
            raise HTTPException(409, 'Username already exists.')

    existing = db.query(User).filter(func.lower(User.email) == payload.email.lower()).first()
    if existing:
        raise HTTPException(409, 'An account with this email already exists.')

    assigned_username = payload.username
    if not assigned_username:
        base = ''.join(ch if ch.isalnum() or ch in '_.-' else '_' for ch in payload.email.split('@')[0])[:32] or 'user'
        if len(base) < 3:
            base = f'{base}_user'
        candidate = base
        if db.query(User).filter(func.lower(User.username) == candidate.lower()).first():
            candidate = f'{base}_{secrets.token_hex(3)}'
        assigned_username = candidate

    user = User(
        username=assigned_username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=(payload.full_name or '').strip() or None,
    )
    db.add(user)
    db.flush()
    ensure_builtin_rag_system(db, user.id)
    token = create_access_token(user.id, user.email)
    return {
        'access_token': token,
        'token_type': 'bearer',
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'full_name': user.full_name,
        },
    }


@router.post('/login')
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    remote = request.client.host if request.client else 'unknown'
    ident = payload.email.lower()
    enforce_rate_limit(f'{remote}:{ident}', max_attempts=8, window_seconds=600, detail='Too many attempts. Please wait 10 minutes.')

    user = (
        db.query(User)
        .filter(or_(func.lower(User.email) == ident, func.lower(User.username) == ident))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, 'Username/email or password is incorrect.')

    clear_rate_limit(f'{remote}:{ident}')
    ensure_builtin_rag_system(db, user.id)
    token = create_access_token(user.id, user.email)
    user_setting = db.query(UserSetting).filter(UserSetting.user_id == user.id).first()
    smtp_override = None
    if user_setting and user_setting.smtp_enabled:
        smtp_override = {
            'smtp_enabled': user_setting.smtp_enabled,
            'smtp_host': user_setting.smtp_host,
            'smtp_port': user_setting.smtp_port,
            'smtp_user': user_setting.smtp_user,
            'smtp_password': decrypt_secret_str(user_setting.smtp_password_enc),
            'smtp_from': user_setting.smtp_from,
        }
    notification = send_login_notification(user.email, smtp_override=smtp_override)
    return {
        'access_token': token,
        'token_type': 'bearer',
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'full_name': user.full_name,
        },
        'notification': notification,
    }


@router.get('/me')
def me(user=Depends(current_user)):
    return {
        'user': {
            'id': user['id'],
            'username': user.get('username'),
            'email': user['email'],
            'full_name': user.get('full_name'),
        }
    }
