"""管理员权限与账号管理"""
import os
import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "users.db")
AUTH_CODE_KEY = "admin_auth_code_hash"
# 项目内置初始管理员（与 .env / 数据库合并，确保 KQS 等账号始终可用）
BOOTSTRAP_ADMIN_USERNAMES = ["KQS"]


def _get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_admin_db():
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admins (
                username TEXT NOT NULL UNIQUE,
                added_by TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_settings (
                key TEXT NOT NULL PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT DEFAULT (datetime('now', 'localtime')),
                updated_by TEXT
            )
            """
        )


def _env_admin_names():
    raw = os.environ.get("ADMIN_USERNAMES", "").strip()
    if not raw:
        return set()
    return {n.strip() for n in raw.split(",") if n.strip()}


def _db_admin_names():
    init_admin_db()
    with _get_conn() as conn:
        rows = conn.execute("SELECT username FROM admins ORDER BY username").fetchall()
    return {row["username"] for row in rows}


def _bootstrap_admin_names():
    return {n.strip() for n in BOOTSTRAP_ADMIN_USERNAMES if n and n.strip()}


def get_all_admin_usernames():
    return _env_admin_names() | _db_admin_names() | _bootstrap_admin_names()


def _username_matches(name: str, admin_name: str) -> bool:
    name = (name or "").strip()
    admin_name = (admin_name or "").strip()
    if not name or not admin_name:
        return False
    return name == admin_name or name.lower() == admin_name.lower()


def is_env_admin(username: str) -> bool:
    username = (username or "").strip()
    return any(_username_matches(username, n) for n in _env_admin_names())


def is_admin_user(user) -> bool:
    if not user or not isinstance(user, dict):
        return False
    name = (user.get("name") or user.get("username") or "").strip()
    if not name:
        return False
    return any(_username_matches(name, admin) for admin in get_all_admin_usernames())


def sync_env_admins_to_db():
    """将 .env 与内置管理员同步入库，避免环境变量未生效时丢失管理员。"""
    init_admin_db()
    all_names = _env_admin_names() | _bootstrap_admin_names()
    if not all_names:
        return
    with _get_conn() as conn:
        for name in all_names:
            conn.execute(
                """
                INSERT INTO admins (username, added_by)
                VALUES (?, ?)
                ON CONFLICT(username) DO UPDATE SET
                    added_by = CASE
                        WHEN admins.added_by IS NULL OR admins.added_by = '' THEN excluded.added_by
                        WHEN admins.added_by = 'env-sync' THEN excluded.added_by
                        ELSE admins.added_by
                    END
                """,
                (name, "env-sync"),
            )


def admin_auth_configured() -> bool:
    return _db_auth_configured() or bool(os.environ.get("ADMIN_AUTH_CODE", "").strip())


def _db_auth_configured() -> bool:
    init_admin_db()
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM admin_settings WHERE key = ?",
            (AUTH_CODE_KEY,),
        ).fetchone()
    return bool(row and row["value"])


def admin_auth_source() -> str:
    if _db_auth_configured():
        return "web"
    if os.environ.get("ADMIN_AUTH_CODE", "").strip():
        return "env"
    return "none"


def verify_admin_auth_code(code: str) -> bool:
    code = (code or "").strip()
    if not code:
        return False
    init_admin_db()
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM admin_settings WHERE key = ?",
            (AUTH_CODE_KEY,),
        ).fetchone()
    if row and row["value"]:
        return check_password_hash(row["value"], code)
    expected = os.environ.get("ADMIN_AUTH_CODE", "").strip()
    if expected:
        return code == expected
    return False


def set_admin_auth_code(new_code: str, operator: str, old_code: str = None):
    new_code = (new_code or "").strip()
    operator = (operator or "").strip()
    old_code = (old_code or "").strip() or None
    if len(new_code) < 4 or len(new_code) > 32:
        return False, "认证码长度需 4-32 位"
    if not is_admin_user({"name": operator}):
        return False, "需要管理员权限"
    if admin_auth_configured():
        if not old_code or not verify_admin_auth_code(old_code):
            return False, "原认证码错误"
    init_admin_db()
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO admin_settings (key, value, updated_by, updated_at)
            VALUES (?, ?, ?, datetime('now', 'localtime'))
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_by = excluded.updated_by,
                updated_at = datetime('now', 'localtime')
            """,
            (AUTH_CODE_KEY, generate_password_hash(new_code), operator or None),
        )
    return True, None


def is_admin_session_verified(session_obj) -> bool:
    if not admin_auth_configured():
        return True
    return session_obj.get("admin_verified") is True


def mark_admin_session_verified(session_obj, verified: bool = True):
    session_obj["admin_verified"] = bool(verified)
    session_obj.modified = True


def admin_auth_status(session_obj, user) -> dict:
    configured = admin_auth_configured()
    verified = is_admin_session_verified(session_obj) if configured else True
    return {
        "configured": configured,
        "verified": verified,
        "source": admin_auth_source(),
        "canBootstrap": not _db_auth_configured() and is_admin_user(user),
    }


def list_admins():
    init_admin_db()
    env_names = _env_admin_names()
    bootstrap_names = _bootstrap_admin_names()
    all_names = sorted(get_all_admin_usernames())
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT username, added_by, created_at FROM admins ORDER BY username"
        ).fetchall()
    db_meta = {row["username"]: dict(row) for row in rows}
    items = []
    for name in all_names:
        if name in bootstrap_names:
            items.append({
                "username": name,
                "source": "env",
                "added_by": "系统内置",
                "created_at": "—",
                "removable": False,
            })
        elif name in env_names:
            items.append({
                "username": name,
                "source": "env",
                "added_by": "系统配置 (.env)",
                "created_at": "—",
                "removable": False,
            })
        else:
            meta = db_meta.get(name, {})
            added_by = meta.get("added_by") or "—"
            if added_by == "env-sync":
                added_by = "系统配置 (同步)"
            items.append({
                "username": name,
                "source": "database",
                "added_by": added_by,
                "created_at": meta.get("created_at") or "—",
                "removable": (
                    name not in bootstrap_names
                    and name not in env_names
                    and added_by not in ("env-sync", "系统配置 (同步)", "系统内置")
                ),
            })
    return items


def add_admin_user(username: str, added_by: str):
    username = (username or "").strip()
    added_by = (added_by or "").strip()
    if not username:
        return False, "请填写用户名"
    if len(username) < 2 or len(username) > 12:
        return False, "用户名长度 2-12 位"
    if username in get_all_admin_usernames():
        return False, "该用户已是管理员"

    with _get_conn() as conn:
        row = conn.execute(
            "SELECT username FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not row:
            return False, "用户不存在，请确认对方已注册"

        init_admin_db()
        conn.execute(
            "INSERT INTO admins (username, added_by) VALUES (?, ?)",
            (username, added_by or None),
        )
    return True, None


def remove_admin_user(username: str, operator: str):
    username = (username or "").strip()
    operator = (operator or "").strip()
    if not username:
        return False, "请指定用户名"
    if is_env_admin(username) or username in _bootstrap_admin_names():
        return False, "该管理员为系统内置或 .env 配置，无法在页面移除"
    if username == operator:
        return False, "不能移除自己的管理员权限"
    if username not in _db_admin_names():
        return False, "该用户不是通过管理页添加的管理员"

    with _get_conn() as conn:
        row = conn.execute(
            "SELECT added_by FROM admins WHERE username = ?",
            (username,),
        ).fetchone()
        if row and row["added_by"] == "env-sync":
            return False, "该管理员由 .env 配置同步，无法在页面移除"
        cur = conn.execute("DELETE FROM admins WHERE username = ?", (username,))
        if cur.rowcount == 0:
            return False, "管理员记录不存在"
    return True, None


def user_public(user):
    if not user:
        return None
    return {
        "name": user.get("name"),
        "email": user.get("email"),
        "isAdmin": is_admin_user(user),
    }
