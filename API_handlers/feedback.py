"""用户问题反馈存储"""
import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "users.db")


def _get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_feedback_db():
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                contact TEXT,
                username TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
            """
        )


def save_feedback(category: str, content: str, contact: str = "", username: str = ""):
    category = (category or "").strip()
    content = (content or "").strip()
    contact = (contact or "").strip()
    username = (username or "").strip()

    if not category:
        return None, "请选择反馈类型"
    if not content or len(content) < 5:
        return None, "反馈内容至少 5 个字"
    if len(content) > 2000:
        return None, "反馈内容不超过 2000 字"

    with _get_conn() as conn:
        conn.execute(
            "INSERT INTO feedback (category, content, contact, username) VALUES (?, ?, ?, ?)",
            (category, content, contact, username),
        )
        row = conn.execute("SELECT last_insert_rowid() AS id").fetchone()
    return {"id": row["id"], "category": category}, None


def list_feedback(limit: int = 200):
    limit = max(1, min(int(limit or 200), 500))
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, category, content, contact, username, created_at
            FROM feedback
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
