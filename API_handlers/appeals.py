"""账号封禁申诉"""
import os
import sqlite3

from API_handlers.auth import _get_conn, find_user_record, init_db

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "users.db")


def init_appeals_db():
    init_db()
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS appeals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT,
                content TEXT NOT NULL,
                contact TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
            """
        )


def save_appeal(username: str, content: str, contact: str = "", email: str = ""):
    username = (username or "").strip()
    content = (content or "").strip()
    contact = (contact or "").strip()
    email = (email or "").strip().lower()

    if not username:
        return None, "请填写用户名"
    if len(username) < 2 or len(username) > 12:
        return None, "用户名格式不正确"
    if not content or len(content) < 10:
        return None, "申诉内容至少 10 个字"
    if len(content) > 2000:
        return None, "申诉内容不超过 2000 字"

    row = find_user_record(username)
    if not row:
        return None, "未找到该用户名，请确认后重试"
    if not row.get("is_banned"):
        return None, "该账号未处于封禁状态，如有问题请使用问题反馈"
    if email and email != (row.get("email") or "").lower():
        return None, "邮箱与注册信息不一致"

    with _get_conn() as conn:
        pending = conn.execute(
            """
            SELECT 1 FROM appeals
            WHERE username = ? AND status = 'pending'
            LIMIT 1
            """,
            (username,),
        ).fetchone()
        if pending:
            return None, "您已有待处理的申诉，请耐心等待管理员审核"

        conn.execute(
            """
            INSERT INTO appeals (username, email, content, contact)
            VALUES (?, ?, ?, ?)
            """,
            (username, row.get("email") or email, content, contact),
        )
        appeal_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    return {"id": appeal_id, "username": username}, None


def list_appeals(limit: int = 200):
    init_appeals_db()
    limit = max(1, min(int(limit or 200), 500))
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, username, email, content, contact, status, created_at
            FROM appeals
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
