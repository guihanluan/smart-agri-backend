"""QQ 邮箱等 SMTP 发信（验证码、通知）"""
import os
import smtplib
import ssl
from email.mime.text import MIMEText
from email.utils import formataddr


def smtp_configured() -> bool:
    return bool(os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASS"))


def _smtp_settings():
    host = os.environ.get("SMTP_HOST", "smtp.qq.com")
    port = int(os.environ.get("SMTP_PORT", "465"))
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASS", "").strip()
    sender_name = os.environ.get("SMTP_FROM_NAME", "农业地理信息Agent")
    use_ssl = os.environ.get("SMTP_USE_SSL", "1") != "0"
    return host, port, user, password, sender_name, use_ssl


def send_email(to_addr: str, subject: str, body: str):
    """发送纯文本邮件。未配置 SMTP 时返回 (False, 错误信息)。"""
    to_addr = (to_addr or "").strip().lower()
    if not to_addr:
        return False, "收件邮箱不能为空"
    if not smtp_configured():
        return False, "邮件服务未配置，请在 .env 中设置 SMTP_USER 与 SMTP_PASS"

    host, port, user, password, sender_name, use_ssl = _smtp_settings()
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = formataddr((sender_name, user))
    msg["To"] = to_addr

    try:
        if use_ssl:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, context=context, timeout=20) as smtp:
                smtp.login(user, password)
                smtp.sendmail(user, [to_addr], msg.as_string())
        else:
            with smtplib.SMTP(host, port, timeout=20) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(user, password)
                smtp.sendmail(user, [to_addr], msg.as_string())
    except smtplib.SMTPAuthenticationError:
        return False, "SMTP 认证失败，请检查 QQ 邮箱授权码是否正确"
    except Exception as exc:
        return False, f"邮件发送失败：{exc}"

    return True, None


def send_verification_code(to_addr: str, code: str, purpose: str):
    purpose_label = {
        "register": "注册验证",
        "login": "登录验证",
        "reset": "密码重置",
    }.get(purpose, "验证")
    subject = f"【农业地理信息Agent】{purpose_label}码"
    body = (
        f"您的验证码是：{code}\n\n"
        f"用途：{purpose_label}\n"
        f"有效期 10 分钟，请勿泄露给他人。\n\n"
        f"如非本人操作，请忽略此邮件。"
    )
    return send_email(to_addr, subject, body)
