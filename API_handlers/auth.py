import os
import re
import sqlite3
from werkzeug.security import check_password_hash, generate_password_hash

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "users.db")


def _get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        _ensure_ban_columns(conn)


def _ensure_ban_columns(conn):
    cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "is_banned" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0")
    if "banned_reason" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN banned_reason TEXT")
    if "banned_at" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN banned_at TEXT")
    if "banned_by" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN banned_by TEXT")


def _row_ban_info(row) -> dict | None:
    if not row or not row["is_banned"]:
        return None
    return {
        "banned": True,
        "banReason": (row["banned_reason"] or "违反平台规定").strip(),
        "bannedAt": row["banned_at"],
    }


def find_user_record(account: str):
    account = (account or "").strip()
    if not account:
        return None
    init_db()
    with _get_conn() as conn:
        row = conn.execute(
            """
            SELECT id, username, email, is_banned, banned_reason, banned_at, banned_by, created_at
            FROM users
            WHERE username = ? OR email = ?
            """,
            (account, account.lower()),
        ).fetchone()
    return dict(row) if row else None


def is_user_banned(account: str) -> bool:
    row = find_user_record(account)
    return bool(row and row.get("is_banned"))


def _login_ban_error(row):
    info = _row_ban_info(row)
    if not info:
        return None
    return info["banReason"]


def _valid_email(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email))


def login_user_by_email(email: str):
    email = (email or "").strip().lower()
    if not email:
        return None, "请填写邮箱"

    with _get_conn() as conn:
        row = conn.execute(
            """
            SELECT username, email, is_banned, banned_reason, banned_at
            FROM users WHERE email = ?
            """,
            (email,),
        ).fetchone()

    if not row:
        return None, "该邮箱尚未注册"

    if row["is_banned"]:
        return None, "账号已被封禁", _row_ban_info(row)

    return {"name": row["username"], "email": row["email"]}, None, None


def register_user(username: str, email: str, password: str):
    username = (username or "").strip()
    email = (email or "").strip().lower()
    password = password or ""

    if not username or not email or not password:
        return None, "请填写完整信息"
    if len(username) < 2 or len(username) > 12:
        return None, "用户名长度2-12位"
    if not _valid_email(email):
        return None, "邮箱格式不正确"
    if len(password) < 6 or len(password) > 20:
        return None, "密码长度6-20位"

    with _get_conn() as conn:
        exists = conn.execute(
            "SELECT 1 FROM users WHERE username = ? OR email = ?",
            (username, email),
        ).fetchone()
        if exists:
            return None, "用户名或邮箱已被注册"

        conn.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
            (username, email, generate_password_hash(password)),
        )

    return {"name": username, "email": email}, None


def login_user(account: str, password: str):
    account = (account or "").strip()
    password = password or ""

    if not account or not password:
        return None, "请填写完整信息"

    with _get_conn() as conn:
        row = conn.execute(
            """
            SELECT username, email, password_hash, is_banned, banned_reason, banned_at
            FROM users
            WHERE username = ? OR email = ?
            """,
            (account, account.lower()),
        ).fetchone()

    if not row or not check_password_hash(row["password_hash"], password):
        return None, "用户名或密码错误", None

    if row["is_banned"]:
        return None, "账号已被封禁", _row_ban_info(row)

    return {"name": row["username"], "email": row["email"]}, None, None


def reset_password_by_email(email: str, new_password: str):
    email = (email or "").strip().lower()
    new_password = new_password or ""

    if not email:
        return None, "请填写邮箱"
    if not _valid_email(email):
        return None, "邮箱格式不正确"
    if len(new_password) < 6 or len(new_password) > 20:
        return None, "密码长度6-20位"

    with _get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if not row:
            return None, "该邮箱尚未注册"
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE email = ?",
            (generate_password_hash(new_password), email),
        )

    return {"email": email}, None


def get_session_user(session_obj):
    """从 Flask session 读取当前用户，未登录返回 None。"""
    user = session_obj.get("user")
    if not user or not isinstance(user, dict):
        return None
    return user


def list_users(limit=500, search: str = "", banned_only: bool = False):
    """列出已注册用户（不含密码），供管理员选择或搜索。"""
    limit = max(1, min(int(limit or 500), 1000))
    init_db()
    clauses = []
    params = []
    q = (search or "").strip()
    if q:
        like = f"%{q}%"
        clauses.append("(username LIKE ? OR email LIKE ?)")
        params.extend([like, like])
    if banned_only:
        clauses.append("is_banned = 1")
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    with _get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT username, email, created_at, is_banned, banned_reason, banned_at, banned_by
            FROM users
            {where}
            ORDER BY is_banned DESC, created_at DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def ban_user(username: str, reason: str, operator: str):
    username = (username or "").strip()
    reason = (reason or "违反平台规定").strip()
    operator = (operator or "").strip()
    if not username:
        return False, "请指定用户名"
    if len(reason) < 2:
        return False, "请填写封禁原因（至少 2 字）"
    if len(reason) > 200:
        return False, "封禁原因不超过 200 字"

    init_db()
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT username, is_banned FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not row:
            return False, "用户不存在"
        if row["is_banned"]:
            return False, "该账号已处于封禁状态"
        conn.execute(
            """
            UPDATE users
            SET is_banned = 1, banned_reason = ?, banned_at = datetime('now', 'localtime'), banned_by = ?
            WHERE username = ?
            """,
            (reason, operator or "管理员", username),
        )
    return True, None


def unban_user(username: str, operator: str = ""):
    username = (username or "").strip()
    if not username:
        return False, "请指定用户名"
    init_db()
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT username, is_banned FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not row:
            return False, "用户不存在"
        if not row["is_banned"]:
            return False, "该账号未被封禁"
        conn.execute(
            """
            UPDATE users
            SET is_banned = 0, banned_reason = NULL, banned_at = NULL, banned_by = NULL
            WHERE username = ?
            """,
            (username,),
        )
    return True, None


def save_session_user(session_obj, user):
    """写入登录会话并标记为持久 Cookie。"""
    session_obj.permanent = True
    session_obj["user"] = user
    session_obj.modified = True
