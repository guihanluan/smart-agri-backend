import os
import secrets
from datetime import timedelta
from functools import wraps
from flask_cors import CORS
from flask import Flask, jsonify, request, send_from_directory, session

from API_handlers.admin import (
    add_admin_user,
    admin_auth_configured,
    admin_auth_source,
    admin_auth_status,
    get_all_admin_usernames,
    init_admin_db,
    is_admin_session_verified,
    is_admin_user,
    list_admins,
    mark_admin_session_verified,
    remove_admin_user,
    set_admin_auth_code,
    sync_env_admins_to_db,
    user_public,
    verify_admin_auth_code,
)
from API_handlers.auth import (
    ban_user,
    get_session_user,
    init_db,
    list_users,
    login_user,
    login_user_by_email,
    find_user_record,
    register_user,
    reset_password_by_email,
    save_session_user,
    unban_user,
)
from API_handlers.appeals import init_appeals_db, list_appeals, save_appeal
from API_handlers.email_service import smtp_configured
from API_handlers.feedback import init_feedback_db, list_feedback, save_feedback
from API_handlers.verification import init_verification_db, send_code, verify_code
from API_handlers.crop_images import (
    CROP_DIR,
    count_valid_jpgs,
    ensure_crop_images,
    ensure_crop_svgs,
    normalize_crop_key,
    resolve_crop_image_file,
)
from API_handlers.region_stats import get_available_years, get_location_stats, get_region_stats, get_yearly_climate_trends

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
SECRET_PATH = os.path.join(BASE_DIR, "data", ".flask_secret")
ENV_PATH = os.path.join(BASE_DIR, ".env")


def load_dotenv(path):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            # 项目 .env 优先于系统环境变量，避免旧环境变量覆盖配置
            if key:
                os.environ[key] = value


load_dotenv(ENV_PATH)

# 启动时同步 .env 管理员到数据库，避免首次请求前权限未生效
init_db()
init_admin_db()
sync_env_admins_to_db()


def load_secret_key():
    env_key = os.environ.get("FLASK_SECRET_KEY")
    if env_key:
        return env_key
    if os.path.exists(SECRET_PATH):
        with open(SECRET_PATH, "r", encoding="utf-8") as fh:
            stored = fh.read().strip()
            if stored:
                return stored
    key = secrets.token_hex(32)
    os.makedirs(os.path.dirname(SECRET_PATH), exist_ok=True)
    with open(SECRET_PATH, "w", encoding="utf-8") as fh:
        fh.write(key)
    return key


app = Flask(__name__, static_folder=BASE_DIR, static_url_path="")
CORS(app)
app.secret_key = load_secret_key()
app.config.update(
    SESSION_COOKIE_NAME="agri_agent_session",
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_PATH="/",
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
)


@app.before_request
def ensure_db():
    init_db()
    init_admin_db()
    sync_env_admins_to_db()
    init_feedback_db()
    init_verification_db()
    init_appeals_db()


def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not get_session_user(session):
            return jsonify({"ok": False, "error": "请先登录"}), 401
        return f(*args, **kwargs)

    return wrapped


def admin_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        user = get_session_user(session)
        if not user:
            return jsonify({"ok": False, "error": "请先登录"}), 401
        if not is_admin_user(user):
            return jsonify({"ok": False, "error": "需要管理员权限"}), 403
        if admin_auth_configured() and not is_admin_session_verified(session):
            return jsonify({
                "ok": False,
                "error": "请先输入管理员认证码",
                "needVerify": True,
            }), 403
        return f(*args, **kwargs)

    return wrapped


def admin_login_required(f):
    """仅校验已登录且为管理员，不要求认证码（用于验证/设置认证码）。"""
    @wraps(f)
    def wrapped(*args, **kwargs):
        user = get_session_user(session)
        if not user:
            return jsonify({"ok": False, "error": "请先登录"}), 401
        if not is_admin_user(user):
            return jsonify({"ok": False, "error": "需要管理员权限"}), 403
        return f(*args, **kwargs)

    return wrapped


def _banned_login_response(error, ban_info):
    return jsonify({
        "ok": False,
        "error": error or "账号已被封禁",
        "banned": True,
        "banReason": (ban_info or {}).get("banReason"),
        "bannedAt": (ban_info or {}).get("bannedAt"),
    }), 403


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/products")
@app.route("/products/overview")
@app.route("/products/typical")
@app.route("/products/map")
@app.route("/products/core")
@app.route("/products/core/data-fusion")
@app.route("/products/core/ai-recommend")
@app.route("/products/core/geo-visual")
@app.route("/products/core/alert")
def products_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/scenarios")
@app.route("/scenarios/government")
@app.route("/scenarios/research")
@app.route("/scenarios/farming")
@app.route("/scenarios/value")
def scenarios_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/about")
def about_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/guide")
def guide_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/faq")
def faq_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/data")
def data_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/changelog")
def changelog_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/crops")
def crops_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/provinces")
def provinces_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/news")
def news_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/cases")
def cases_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/feedback")
def feedback_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/static/<path:filename>")
def serve_static(filename):
    return send_from_directory(STATIC_DIR, filename)


@app.route("/api/crop-image/<key>")
def api_crop_image(key):
    """返回本地 JPG/SVG 作物图；无 JPG 时尝试懒加载下载。"""
    crop_key = normalize_crop_key(key)
    try_remote = request.args.get("remote", "1") != "0"
    resolved = resolve_crop_image_file(crop_key, try_remote=try_remote)
    if not resolved:
        return jsonify({"ok": False, "error": "作物图片不存在"}), 404
    directory, filename = resolved
    mimetype = "image/svg+xml" if filename.endswith(".svg") else None
    return send_from_directory(directory, filename, mimetype=mimetype)


@app.route("/admin")
def admin_page():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/api/auth/config", methods=["GET"])
def api_auth_config():
    return jsonify({
        "ok": True,
        "emailEnabled": smtp_configured(),
        "requireRegisterCode": smtp_configured(),
    })


@app.route("/api/auth/send-code", methods=["POST"])
def api_send_code():
    data = request.get_json(silent=True) or {}
    result, error = send_code(data.get("email", ""), data.get("purpose", ""))
    if error:
        return jsonify({"ok": False, "error": error}), 400
    return jsonify({"ok": True, "message": "验证码已发送，请查收邮件", **result})


@app.route("/api/auth/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    if smtp_configured():
        code = data.get("code", "")
        if not verify_code(email, code, "register"):
            return jsonify({"ok": False, "error": "邮箱验证码错误或已过期"}), 400

    user, error = register_user(
        data.get("username", ""),
        email,
        data.get("password", ""),
    )
    if error:
        return jsonify({"ok": False, "error": error}), 400

    save_session_user(session, user)
    return jsonify({"ok": True, "user": user_public(user)})


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    user, error, ban_info = login_user(
        data.get("username", ""),
        data.get("password", ""),
    )
    if ban_info:
        return _banned_login_response(error, ban_info)
    if error:
        return jsonify({"ok": False, "error": error}), 401

    save_session_user(session, user)
    return jsonify({"ok": True, "user": user_public(user)})


@app.route("/api/auth/reset-password", methods=["POST"])
def api_reset_password():
    if not smtp_configured():
        return jsonify({"ok": False, "error": "密码找回未启用，请联系管理员配置邮箱服务"}), 400

    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    code = data.get("code", "")
    password = data.get("password", "")

    if not verify_code(email, code, "reset"):
        return jsonify({"ok": False, "error": "邮箱验证码错误或已过期"}), 400

    _, error = reset_password_by_email(email, password)
    if error:
        return jsonify({"ok": False, "error": error}), 400

    return jsonify({"ok": True, "message": "密码已重置，请使用新密码登录"})


@app.route("/api/auth/login-code", methods=["POST"])
def api_login_code():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    code = data.get("code", "")

    if not smtp_configured():
        return jsonify({"ok": False, "error": "验证码登录未启用，请配置 SMTP"}), 400
    if not verify_code(email, code, "login"):
        return jsonify({"ok": False, "error": "验证码错误或已过期"}), 400

    user, error, ban_info = login_user_by_email(email)
    if ban_info:
        return _banned_login_response(error, ban_info)
    if error:
        return jsonify({"ok": False, "error": error}), 401

    save_session_user(session, user)
    return jsonify({"ok": True, "user": user_public(user)})


@app.route("/api/auth/me", methods=["GET"])
def api_me():
    user = get_session_user(session)
    if not user:
        return jsonify({"ok": False, "user": None}), 401
    record = find_user_record(user.get("name") or "")
    if record and record.get("is_banned"):
        session.clear()
        return jsonify({
            "ok": False,
            "user": None,
            "banned": True,
            "banReason": record.get("banned_reason") or "违反平台规定",
        }), 401
    return jsonify({"ok": True, "user": user_public(user)})


@app.route("/api/appeal", methods=["POST"])
def api_submit_appeal():
    data = request.get_json(silent=True) or {}
    result, error = save_appeal(
        data.get("username", ""),
        data.get("content", ""),
        data.get("contact", ""),
        data.get("email", ""),
    )
    if error:
        return jsonify({"ok": False, "error": error}), 400
    return jsonify({"ok": True, "message": "申诉已提交，请等待管理员审核", **result})


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.pop("admin_verified", None)
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/admin/appeals", methods=["GET"])
@admin_required
def api_admin_appeals():
    limit = request.args.get("limit", 200, type=int)
    items = list_appeals(limit)
    return jsonify({"ok": True, "items": items, "total": len(items)})


@app.route("/api/admin/users/ban", methods=["POST"])
@admin_required
def api_admin_ban_user():
    if not admin_auth_configured():
        return jsonify({"ok": False, "error": "请先在管理页设置管理员认证码"}), 400

    data = request.get_json(silent=True) or {}
    auth_code = (data.get("authCode") or "").strip()
    if not verify_admin_auth_code(auth_code):
        return jsonify({"ok": False, "error": "管理员认证码错误"}), 403

    username = (data.get("username") or "").strip()
    if is_admin_user({"name": username}):
        return jsonify({"ok": False, "error": "不能封禁管理员账号"}), 400

    operator = get_session_user(session)
    ok, error = ban_user(username, data.get("reason", ""), operator.get("name") if operator else "")
    if not ok:
        return jsonify({"ok": False, "error": error}), 400
    return jsonify({"ok": True, "message": f"已封禁账号「{username}」"})


@app.route("/api/admin/users/unban", methods=["POST"])
@admin_required
def api_admin_unban_user():
    if not admin_auth_configured():
        return jsonify({"ok": False, "error": "请先在管理页设置管理员认证码"}), 400

    data = request.get_json(silent=True) or {}
    auth_code = (data.get("authCode") or "").strip()
    if not verify_admin_auth_code(auth_code):
        return jsonify({"ok": False, "error": "管理员认证码错误"}), 403

    operator = get_session_user(session)
    ok, error = unban_user(data.get("username", ""), operator.get("name") if operator else "")
    if not ok:
        return jsonify({"ok": False, "error": error}), 400
    return jsonify({"ok": True, "message": "已解除封禁"})


@app.route("/api/admin/auth-status", methods=["GET"])
@admin_login_required
def api_admin_auth_status():
    user = get_session_user(session)
    status = admin_auth_status(session, user)
    return jsonify({"ok": True, **status, "authSource": admin_auth_source()})


@app.route("/api/admin/verify", methods=["POST"])
@admin_login_required
def api_admin_verify():
    if not admin_auth_configured():
        return jsonify({"ok": False, "error": "尚未设置管理员认证码，请先在本页设置"}), 400
    data = request.get_json(silent=True) or {}
    auth_code = (data.get("authCode") or "").strip()
    if not verify_admin_auth_code(auth_code):
        return jsonify({"ok": False, "error": "管理员认证码错误"}), 403
    mark_admin_session_verified(session, True)
    return jsonify({"ok": True, "message": "验证成功", "verified": True})


@app.route("/api/admin/auth-code", methods=["POST"])
@admin_login_required
def api_admin_set_auth_code():
    user = get_session_user(session)
    data = request.get_json(silent=True) or {}
    new_code = (data.get("newCode") or data.get("authCode") or "").strip()
    old_code = (data.get("oldCode") or "").strip() or None
    ok, error = set_admin_auth_code(new_code, user.get("name") if user else "", old_code)
    if not ok:
        return jsonify({"ok": False, "error": error}), 400
    mark_admin_session_verified(session, True)
    return jsonify({
        "ok": True,
        "message": "管理员认证码已保存",
        "configured": True,
        "source": admin_auth_source(),
    })


@app.route("/api/admin/feedback", methods=["GET"])
@admin_required
def api_admin_feedback():
    limit = request.args.get("limit", 200, type=int)
    items = list_feedback(limit)
    return jsonify({"ok": True, "items": items, "total": len(items)})


@app.route("/api/admin/admins", methods=["GET"])
@admin_required
def api_admin_list_admins():
    return jsonify({
        "ok": True,
        "items": list_admins(),
        "authConfigured": admin_auth_configured(),
    })


@app.route("/api/admin/users", methods=["GET"])
@admin_required
def api_admin_list_users():
    limit = request.args.get("limit", 500, type=int)
    search = request.args.get("q", "")
    banned_only = request.args.get("banned", "").lower() in ("1", "true", "yes")
    admin_names = {a["username"] for a in list_admins()}
    users = []
    for row in list_users(limit, search=search, banned_only=banned_only):
        users.append({
            **row,
            "isAdmin": row["username"] in admin_names,
            "isBanned": bool(row.get("is_banned")),
        })
    return jsonify({"ok": True, "items": users, "total": len(users)})


@app.route("/api/admin/admins", methods=["POST"])
@admin_required
def api_admin_add_admin():
    if not admin_auth_configured():
        return jsonify({
            "ok": False,
            "error": "请先在管理页设置管理员认证码",
        }), 400

    data = request.get_json(silent=True) or {}
    auth_code = (data.get("authCode") or "").strip()
    if not verify_admin_auth_code(auth_code):
        return jsonify({"ok": False, "error": "管理员认证码错误"}), 403

    operator = get_session_user(session)
    ok, error = add_admin_user(data.get("username", ""), operator.get("name") if operator else "")
    if not ok:
        return jsonify({"ok": False, "error": error}), 400
    return jsonify({"ok": True, "items": list_admins(), "message": "已添加管理员"})


@app.route("/api/admin/admins", methods=["DELETE"])
@admin_required
def api_admin_remove_admin():
    if not admin_auth_configured():
        return jsonify({
            "ok": False,
            "error": "请先在管理页设置管理员认证码",
        }), 400

    data = request.get_json(silent=True) or {}
    auth_code = (data.get("authCode") or "").strip()
    if not verify_admin_auth_code(auth_code):
        return jsonify({"ok": False, "error": "管理员认证码错误"}), 403

    operator = get_session_user(session)
    ok, error = remove_admin_user(
        data.get("username", ""),
        operator.get("name") if operator else "",
    )
    if not ok:
        return jsonify({"ok": False, "error": error}), 400
    return jsonify({"ok": True, "items": list_admins(), "message": "已移除管理员"})


@app.route("/api/map/detail-access", methods=["GET"])
def api_map_detail_access():
    """登录用户获取精细地图模块配置（未登录返回 401）。"""
    user = get_session_user(session)
    if not user:
        return jsonify({"ok": False, "error": "请先登录后再查看精细地图"}), 401

    province = request.args.get("province", "").strip()
    stats = get_region_stats(province) if province else get_region_stats("湖北")
    return jsonify({
        "ok": True,
        "user": user,
        "province": province,
        "detailMapEnabled": True,
        "amapKey": "46eb467d59fb6d3feb910eeeda7cd2b5",
        "amapSecurityCode": "d30b7122bcc169f53c2bcb2d5687da8a",
        **stats,
    })


@app.route("/api/map/region-stats", methods=["GET"])
def api_map_region_stats():
    """登录用户获取各省实时环境指标与历史趋势（整合 SmartAgriHub）。"""
    user = get_session_user(session)
    if not user:
        return jsonify({"ok": False, "error": "请先登录后再查看精细地图"}), 401

    province = request.args.get("province", "").strip()
    if not province:
        return jsonify({"ok": False, "error": "请指定省份"}), 400

    stats = get_region_stats(province)
    return jsonify({"ok": True, "user": user, **stats})


@app.route("/api/map/location-stats", methods=["POST"])
def api_map_location_stats():
    """登录用户点击精细地图后，按区县级位置返回联动环境指标。"""
    user = get_session_user(session)
    if not user:
        return jsonify({"ok": False, "error": "请先登录后再查看精细地图"}), 401

    data = request.get_json(silent=True) or {}
    stats = get_location_stats(
        province=data.get("province", ""),
        district=data.get("district", ""),
        city=data.get("city", ""),
        formatted_address=data.get("formatted_address", ""),
        lng=data.get("lng"),
        lat=data.get("lat"),
        weather=data.get("weather"),
        temperature=data.get("temperature"),
        humidity=data.get("humidity"),
        crop=data.get("crop"),
        crop_en=data.get("crop_en"),
        crops=data.get("crops"),
        crop_info_text=data.get("crop_info_text"),
    )
    return jsonify({"ok": True, "user": user, **stats})


@app.route("/api/map/yearly-climate", methods=["GET"])
def api_map_yearly_climate():
    """登录用户按年份获取区域全年降水与温度趋势。"""
    user = get_session_user(session)
    if not user:
        return jsonify({"ok": False, "error": "请先登录后再查看精细地图"}), 401

    province = request.args.get("province", "").strip()
    district = request.args.get("district", "").strip()
    year = request.args.get("year", type=int)
    if not province:
        return jsonify({"ok": False, "error": "请指定省份"}), 400

    available = get_available_years()
    if year is None:
        year = available[-1]
    if year not in available:
        year = available[-1]

    province_key = province
    location_key = f"{province}:{district}" if district else province
    trends = get_yearly_climate_trends(province, year, location_key=location_key)
    return jsonify({
        "ok": True,
        "user": user,
        "province": trends.get("province") or province,
        "district": district,
        **trends,
    })


@app.route("/api/feedback", methods=["POST"])
def api_feedback():
    """提交问题反馈（登录与否均可）。"""
    data = request.get_json(silent=True) or {}
    user = get_session_user(session)
    username = user["name"] if user else (data.get("username") or "").strip()
    result, error = save_feedback(
        data.get("category", ""),
        data.get("content", ""),
        data.get("contact", ""),
        username,
    )
    if error:
        return jsonify({"ok": False, "error": error}), 400
    return jsonify({"ok": True, "feedback": result, "message": "反馈已提交，感谢您的建议！"})


@app.route("/api/crop-image/status")
def api_crop_image_status():
    """查询本地作物 JPG 缓存数量。"""
    cached, total = count_valid_jpgs()
    return jsonify({
        "ok": True,
        "cached": cached,
        "total": total,
        "complete": cached >= total,
    })

    import os

    if __name__ == '__main__':
        # 让代码优先读取云端分配的端口，如果读取不到（比如在本地），则默认使用 5000 端口
        port = int(os.environ.get('PORT', 5000))
        # 必须将 host 设置为 '0.0.0.0'，否则外网无法访问
        app.run(host='0.0.0.0', port=port)
    os.environ.setdefault("AGRI_SKIP_CROP_DOWNLOAD", "1")
    init_db()
    init_feedback_db()
    os.makedirs(CROP_DIR, exist_ok=True)
    ensure_crop_svgs(force=False)
    cached, total = count_valid_jpgs()
    print(f"[作物图] 本地 JPG: {cached}/{total}（手动放置见 static/images/crops/放置说明.txt）")
    print("=" * 50)
    print("农业地理信息 Agent 已启动")
    print("请在浏览器打开: http://127.0.0.1:5000")
    print("（请始终用同一地址访问，不要混用 localhost 与 127.0.0.1）")
    print("登录后可从省份详情进入精细地图（SmartAgriHub 能力）")
    if smtp_configured():
        print("邮箱验证码：已启用（QQ SMTP）")
    else:
        print("邮箱验证码：未配置（复制 .env.example 为 .env 并填写 QQ 授权码）")
    admin_names = ", ".join(sorted(get_all_admin_usernames()))
    if admin_names:
        print(f"管理员账号：{admin_names} → 管理后台 http://127.0.0.1:5000/admin")
    print("内置管理员：KQS（始终拥有管理权限）")
    if admin_auth_configured():
        print("管理员认证码：已配置（可在管理页添加新管理员）")
    else:
        print("管理员认证码：未配置（在 .env 设置 ADMIN_AUTH_CODE 后可添加管理员）")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5000, debug=False)
