import base64
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import socket
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from app import config

SERVER_SESSION_EPOCH = secrets.token_urlsafe(12)


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 310_000)
    return f'pbkdf2_sha256$310000${b64url_encode(salt)}${b64url_encode(digest)}'


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, rounds, salt, digest = stored.split('$')
        if scheme != 'pbkdf2_sha256':
            return False
        calculated = b64url_encode(
            hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), b64url_decode(salt), int(rounds))
        )
        return hmac.compare_digest(calculated, digest)
    except Exception:
        return False


def create_access_token(user_id: int, email: str) -> str:
    now = datetime.now(timezone.utc)
    header = b64url_encode(json.dumps({'alg': 'HS256', 'typ': 'JWT'}, separators=(',', ':')).encode())
    payload = b64url_encode(
        json.dumps(
            {
                'sub': str(user_id),
                'email': email,
                'iat': int(now.timestamp()),
                'exp': int((now + timedelta(hours=config.TOKEN_TTL_HOURS)).timestamp()),
                'sid_epoch': SERVER_SESSION_EPOCH,
            },
            separators=(',', ':'),
        ).encode()
    )
    body = f'{header}.{payload}'
    signature = b64url_encode(hmac.new(config.SECRET_KEY.encode('utf-8'), body.encode('utf-8'), hashlib.sha256).digest())
    return f'{body}.{signature}'


def decode_access_token(token: str) -> dict:
    try:
        header, payload, signature = token.split('.')
        body = f'{header}.{payload}'
        expected = b64url_encode(hmac.new(config.SECRET_KEY.encode('utf-8'), body.encode('utf-8'), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError('Invalid signature')
        data = json.loads(b64url_decode(payload))
        if int(data['exp']) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError('Expired token')
        if data.get('sid_epoch') and data.get('sid_epoch') != SERVER_SESSION_EPOCH:
            raise ValueError('Server restarted; please sign in again')
        return data
    except Exception:
        raise HTTPException(
            status_code=401,
            detail='Session expired or invalid. Please sign in again.',
            headers={'WWW-Authenticate': 'Bearer'},
        )


def _get_fernet() -> Fernet:
    raw = config.CREDENTIAL_ENCRYPTION_KEY
    if raw:
        try:
            return Fernet(raw.encode('utf-8'))
        except Exception:
            digest = hashlib.sha256(raw.encode('utf-8')).digest()
            return Fernet(base64.urlsafe_b64encode(digest))
    derived = hashlib.sha256(f'raglab-cred:{config.SECRET_KEY}'.encode('utf-8')).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_secret_dict(payload: dict) -> str:
    serialized = json.dumps(payload, separators=(',', ':')).encode('utf-8')
    return _get_fernet().encrypt(serialized).decode('utf-8')


def decrypt_secret_dict(token: str | None) -> dict:
    if not token:
        return {}
    try:
        raw = _get_fernet().decrypt(token.encode('utf-8'))
        data = json.loads(raw.decode('utf-8'))
        return data if isinstance(data, dict) else {}
    except (InvalidToken, ValueError):
        return {}


def encrypt_secret_str(value: str) -> str:
    return _get_fernet().encrypt(value.encode('utf-8')).decode('utf-8')


def decrypt_secret_str(token: str | None) -> str:
    if not token:
        return ''
    try:
        return _get_fernet().decrypt(token.encode('utf-8')).decode('utf-8')
    except InvalidToken:
        return ''


def mask_secret(value: str | None) -> str:
    if not value:
        return ''
    if len(value) <= 4:
        return '••••'
    return f'••••{value[-4:]}'


_rate_buckets: dict[str, list[float]] = {}


def enforce_rate_limit(key: str, max_attempts: int = 8, window_seconds: int = 600, detail: str | None = None):
    now = time.time()
    recent = [stamp for stamp in _rate_buckets.get(key, []) if now - stamp < window_seconds]
    if len(recent) >= max_attempts:
        raise HTTPException(
            status_code=429,
            detail=detail or 'Too many requests. Please wait before trying again.',
        )
    recent.append(now)
    _rate_buckets[key] = recent


def clear_rate_limit(key: str):
    _rate_buckets.pop(key, None)


def sanitize_filename(raw_name: str | None) -> str:
    filename = re.split(r'[/\\]', raw_name or '')[-1].strip()
    if not filename or filename in {'.', '..'} or len(filename) > 180 or any(ord(ch) < 32 for ch in filename):
        raise HTTPException(status_code=400, detail='Invalid filename.')
    return filename


def validate_upload_extension(filename: str, allowed_extensions: set[str]):
    ext = Path(filename).suffix.lower()
    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=415,
            detail=f'Unsupported file type. Allowed: {", ".join(sorted(allowed_extensions))}.',
        )
    return ext


# --- SSRF Protection ---

BLOCKED_HOSTNAMES = {
    'localhost',
    'localhost.localdomain',
    'ip6-localhost',
    'ip6-loopback',
    'metadata',
    'metadata.google.internal',
    'metadata.goog',
    '169.254.169.254',
    '100.100.100.200',
    '0.0.0.0',
}

BLOCKED_SUFFIXES = ('.local', '.internal', '.localhost', '.localdomain', '.arpa')

METADATA_NETS = [
    ipaddress.ip_network('169.254.0.0/16'),
    ipaddress.ip_network('fe80::/10'),
    ipaddress.ip_network('fd00:ec2::/32'),
]


class SSRFBlockedError(ValueError):
    """Raised when an external URL targets a forbidden or unsafe destination."""


def _is_ip_disallowed(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address, allow_loopback: bool = False) -> bool:
    for net in METADATA_NETS:
        if ip_obj in net:
            return True
    if ip_obj.is_unspecified or ip_obj.is_multicast or ip_obj.is_reserved:
        return True
    if ip_obj.is_loopback:
        return not allow_loopback
    if ip_obj.is_private or ip_obj.is_link_local:
        return True
    # Carrier-grade NAT 100.64.0.0/10
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in ipaddress.ip_network('100.64.0.0/10'):
        return True
    return False


def validate_external_url(url: str, *, allow_local_override: bool | None = None) -> str:
    """Validate an external HTTP/HTTPS URL against SSRF rules.

    Blocks localhost, loopback, private IPv4/IPv6 ranges, cloud metadata endpoints,
    non-HTTP(S) schemes, embedded userinfo credentials, and DNS names resolving to
    disallowed IP ranges.
    """
    if not url or not isinstance(url, str):
        raise SSRFBlockedError('Endpoint URL is required.')
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {'http', 'https'}:
        raise SSRFBlockedError('Only HTTP and HTTPS endpoint URLs are allowed.')
    if parsed.username or parsed.password:
        raise SSRFBlockedError('Credentials embedded in URLs are not permitted.')
    hostname = (parsed.hostname or '').strip().lower().rstrip('.')
    if not hostname:
        raise SSRFBlockedError('Endpoint URL must include a valid hostname.')

    allow_local = config.ALLOW_LOCAL_INTEGRATIONS if allow_local_override is None else allow_local_override
    if config.APP_ENV == 'production':
        allow_local = False

    # Always block cloud metadata hostnames and .internal/.local suffixes unless explicit loopback
    is_loopback_name = hostname in {'localhost', '127.0.0.1', '::1'}
    if hostname in BLOCKED_HOSTNAMES and not (allow_local and is_loopback_name):
        raise SSRFBlockedError(f'Blocked unsafe or internal destination host: {hostname}.')
    if any(hostname.endswith(suffix) for suffix in BLOCKED_SUFFIXES) and not (allow_local and hostname == 'localhost'):
        raise SSRFBlockedError(f'Blocked internal/local hostname suffix: {hostname}.')

    port = parsed.port or (443 if parsed.scheme.lower() == 'https' else 80)
    if allow_local and is_loopback_name and port < 1024:
        raise SSRFBlockedError('Local testing endpoints must use non-privileged ports (>= 1024).')

    # Direct IP literal check
    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if _is_ip_disallowed(literal_ip, allow_loopback=allow_local):
            raise SSRFBlockedError(f'Blocked private, loopback, or metadata IP address: {hostname}.')
        return cleaned

    # DNS resolution check (prevents DNS rebinding / internal aliases)
    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFBlockedError(f'Could not resolve hostname "{hostname}".') from exc

    if not addr_infos:
        raise SSRFBlockedError(f'No network addresses resolved for "{hostname}".')

    for info in addr_infos:
        ip_str = info[4][0].split('%')[0]
        try:
            resolved_ip = ipaddress.ip_address(ip_str)
        except ValueError as exc:
            raise SSRFBlockedError(f'Invalid resolved IP address for "{hostname}".') from exc
        if _is_ip_disallowed(resolved_ip, allow_loopback=allow_local):
            raise SSRFBlockedError(
                f'Destination "{hostname}" resolved to a blocked private, loopback, or metadata IP ({ip_str}).'
            )

    return cleaned
