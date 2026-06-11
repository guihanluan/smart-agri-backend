"""邮箱验证码存储与校验"""
import random
import sqlite3
from datetime import datetime, timedelta

from API_handlers.auth import _get_conn, _valid_email
from API_handlers.email_service import send_verification_code, smtp_configured

CODE_TTL_MINUTES = 10
RESEND_COOLDOWN_SECONDS = 60
MAX_SENDS_PER_HOUR = 5


def init_verification_db():
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS email_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                code TEXT NOT NULL,
                purpose TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_email_codes_lookup ON email_codes(email, purpose, used)"
        )


def _now():
    return datetime.now()


def _parse_db_time(value: str):
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return _now() - timedelta(days=1)


def _generate_code():
    return f"{random.randint(0, 999999):06d}"


def _recent_send_count(conn, email: str, purpose: str) -> int:
    since = (_now() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    row = conn.execute(
        """
        SELECT COUNT(*) AS cnt FROM email_codes
        WHERE email = ? AND purpose = ? AND created_at >= ?
        """,
        (email, purpose, since),
    ).fetchone()
    return int(row["cnt"]) if row else 0


def _last_send_at(conn, email: str, purpose: str):
    row = conn.execute(
        """
        SELECT created_at FROM email_codes
        WHERE email = ? AND purpose = ?
        ORDER BY id DESC LIMIT 1
        """,
        (email, purpose),
    ).fetchone()
    return _parse_db_time(row["created_at"]) if row else None


def send_code(email: str, purpose: str):
    email = (email or "").strip().lower()
    purpose = (purpose or "").strip().lower()

    if purpose not in ("register", "login", "reset"):
        return None, "无效的验证码用途"
    if not _valid_email(email):
        return None, "邮箱格式不正确"
    if not smtp_configured():
        return None, "邮件服务未配置，请联系管理员在 .env 中配置 QQ 邮箱 SMTP"

    with _get_conn() as conn:
        if purpose == "register":
            exists = conn.execute(
                "SELECT 1 FROM users WHERE email = ?", (email,)
            ).fetchone()
            if exists:
                return None, "该邮箱已被注册"

        if purpose in ("login", "reset"):
            exists = conn.execute(
                "SELECT 1 FROM users WHERE email = ?", (email,)
            ).fetchone()
            if not exists:
                return None, "该邮箱尚未注册"

        if _recent_send_count(conn, email, purpose) >= MAX_SENDS_PER_HOUR:
            return None, "发送过于频繁，请稍后再试"

        last_at = _last_send_at(conn, email, purpose)
        if last_at and (_now() - last_at).total_seconds() < RESEND_COOLDOWN_SECONDS:
            wait = RESEND_COOLDOWN_SECONDS - int((_now() - last_at).total_seconds())
            return None, f"请 {max(wait, 1)} 秒后再获取验证码"

        code = _generate_code()
        expires_at = (_now() + timedelta(minutes=CODE_TTL_MINUTES)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        conn.execute(
            "INSERT INTO email_codes (email, code, purpose, expires_at) VALUES (?, ?, ?, ?)",
            (email, code, purpose, expires_at),
        )

    ok, err = send_verification_code(email, code, purpose)
    if not ok:
        return None, err

    return {"email": email, "expiresIn": CODE_TTL_MINUTES * 60}, None


def verify_code(email: str, code: str, purpose: str, mark_used: bool = True) -> bool:
    email = (email or "").strip().lower()
    code = (code or "").strip()
    purpose = (purpose or "").strip().lower()
    if not email or not code or not purpose:
        return False

    with _get_conn() as conn:
        row = conn.execute(
            """
            SELECT id, expires_at, used FROM email_codes
            WHERE email = ? AND code = ? AND purpose = ?
            ORDER BY id DESC LIMIT 1
            """,
            (email, code, purpose),
        ).fetchone()
        if not row or row["used"]:
            return False
        if _parse_db_time(row["expires_at"]) < _now():
            return False
        if mark_used:
            conn.execute("UPDATE email_codes SET used = 1 WHERE id = ?", (row["id"],))
    return True
