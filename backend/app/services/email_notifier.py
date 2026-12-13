import os
import smtplib
from email.message import EmailMessage


def _resolve_smtp_config(smtp_override: dict | None = None) -> dict:
    cfg = smtp_override or {}
    if cfg.get('smtp_enabled') and cfg.get('smtp_host') and cfg.get('smtp_user') and cfg.get('smtp_password'):
        return {
            'host': str(cfg['smtp_host']).strip(),
            'port': int(cfg.get('smtp_port') or 587),
            'user': str(cfg['smtp_user']).strip(),
            'password': str(cfg['smtp_password']).strip(),
            'sender': str(cfg.get('smtp_from') or cfg['smtp_user']).strip(),
            'source': 'user_settings',
        }

    smtp_host = os.getenv('SMTP_HOST', '').strip()
    smtp_port = int(os.getenv('SMTP_PORT', '587').strip() or '587')
    smtp_user = os.getenv('SMTP_USER', '').strip()
    smtp_pass = os.getenv('SMTP_PASSWORD', '').strip()
    smtp_from = os.getenv('SMTP_FROM', smtp_user).strip()
    if smtp_host and smtp_user and smtp_pass:
        return {
            'host': smtp_host,
            'port': smtp_port,
            'user': smtp_user,
            'password': smtp_pass,
            'sender': smtp_from or smtp_user,
            'source': 'environment',
        }
    return {}


def send_login_notification(
    recipient_email: str,
    smtp_override: dict | None = None,
    *,
    is_test: bool = False,
) -> dict:
    """Send an optional SMTP login confirmation email when SMTP is configured.

    Never raises or blocks authentication if SMTP is unconfigured or unavailable.
    """
    resolved = _resolve_smtp_config(smtp_override)
    if not resolved:
        return {
            'message': 'You are logged in.',
            'email_sent': False,
            'email_status': 'SMTP not configured (enable in Settings or backend/.env)',
        }

    msg = EmailMessage()
    msg['Subject'] = 'RAGLAB — Test Email Alert' if is_test else 'RAGLAB — You are logged in'
    msg['From'] = resolved['sender']
    msg['To'] = recipient_email
    msg.set_content(
        'Hello,\n\n'
        + (
            'This is a test confirmation email from your RAG Quality & Benchmarking Lab settings.\n\n'
            if is_test
            else 'You are logged in to your RAG Quality & Benchmarking Lab workspace.\n\n'
        )
        + 'If this was not you, please rotate your password immediately.\n'
    )

    try:
        if resolved['port'] == 465:
            with smtplib.SMTP_SSL(resolved['host'], resolved['port'], timeout=8) as server:
                server.login(resolved['user'], resolved['password'])
                server.send_message(msg)
        else:
            with smtplib.SMTP(resolved['host'], resolved['port'], timeout=8) as server:
                server.starttls()
                server.login(resolved['user'], resolved['password'])
                server.send_message(msg)
        return {
            'message': 'You are logged in.',
            'email_sent': True,
            'email_status': f'Confirmation email sent to {recipient_email} ({resolved["source"]})',
        }
    except Exception as exc:
        return {
            'message': 'You are logged in.',
            'email_sent': False,
            'email_status': f'Email send failed ({type(exc).__name__}: {str(exc)[:120]})',
        }
