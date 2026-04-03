"""
TokensTransfer — Email service via SMTP relay
"""
import logging
import ssl
import aiosmtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from config import settings

logger = logging.getLogger("tokenstransfer.email")


async def send_email(to: str, subject: str, html: str) -> bool:
    """Send HTML email. Returns True on success."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{settings.smtp_from_name} <{settings.smtp_from}>"
    msg["To"] = to
    msg.attach(MIMEText(html, "html"))

    try:
        await aiosmtplib.send(
            msg,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username or None,
            password=settings.smtp_password or None,
            use_tls=settings.smtp_use_tls,
            start_tls=getattr(settings, 'smtp_start_tls', True),
        )
        logger.info(f"Email sent to {to}: {subject}")
        return True
    except Exception as e:
        logger.error(f"Failed to send email to {to}: {e}")
        return False


async def send_verification_email(email: str, username: str, token: str) -> bool:
    verify_url = f"{settings.frontend_url}/auth/verify?token={token}"
    html = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body {{ margin:0; background:#0a0b0f; font-family: 'DM Sans', -apple-system, sans-serif; }}
    .wrap {{ max-width:540px; margin:40px auto; background:#111318; border-radius:16px; overflow:hidden; border:1px solid #1e2530; }}
    .header {{ background:linear-gradient(135deg,#4f46e5,#7c3aed); padding:32px; text-align:center; }}
    .logo {{ font-size:22px; font-weight:800; color:#fff; letter-spacing:-0.5px; }}
    .logo span {{ color:#a5f3fc; }}
    .body {{ padding:32px; }}
    h2 {{ color:#e2e8f0; font-size:20px; margin:0 0 12px; }}
    p {{ color:#94a3b8; line-height:1.7; margin:0 0 20px; }}
    .btn {{ display:inline-block; background:linear-gradient(135deg,#4f46e5,#7c3aed); color:#fff; padding:14px 32px;
            border-radius:10px; font-weight:700; text-decoration:none; font-size:15px; }}
    .footer {{ padding:20px 32px; border-top:1px solid #1e2530; }}
    .footer p {{ color:#475569; font-size:12px; margin:0; }}
    .tag {{ display:inline-block; background:rgba(16,185,129,0.1); color:#10b981; padding:3px 10px; border-radius:20px; font-size:12px; font-weight:600; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header">
      <div class="logo">Tokens<span>Transfer</span></div>
      <div style="color:rgba(255,255,255,0.7);font-size:13px;margin-top:6px;">Compress. Save. Dominate.</div>
    </div>
    <div class="body">
      <span class="tag">⚡ Account Verification</span>
      <h2 style="margin-top:16px;">Welcome, {username}!</h2>
      <p>You're one click away from slashing your LLM costs by up to <strong style="color:#10b981">95%</strong>.<br>
      Verify your email to activate your API key and start compressing.</p>
      <a href="{verify_url}" class="btn">Verify Email &amp; Get API Key →</a>
      <p style="margin-top:24px;font-size:13px;">Link expires in 24 hours. If you didn't register, ignore this email.</p>
    </div>
    <div class="footer">
      <p>{verify_url}</p>
    </div>
  </div>
</body>
</html>"""
    return await send_email(email, "Verify your TokensTransfer account ⚡", html)


async def send_api_key_email(email: str, username: str, api_key: str) -> bool:
    html = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body {{ margin:0; background:#0a0b0f; font-family: 'DM Sans', -apple-system, sans-serif; }}
    .wrap {{ max-width:540px; margin:40px auto; background:#111318; border-radius:16px; overflow:hidden; border:1px solid #1e2530; }}
    .header {{ background:linear-gradient(135deg,#059669,#0d9488); padding:32px; text-align:center; }}
    .logo {{ font-size:22px; font-weight:800; color:#fff; letter-spacing:-0.5px; }}
    .body {{ padding:32px; }}
    h2 {{ color:#e2e8f0; font-size:20px; margin:0 0 12px; }}
    p {{ color:#94a3b8; line-height:1.7; margin:0 0 20px; }}
    .key-box {{ background:#0a0b0f; border:1px solid #10b981; border-radius:10px; padding:16px 20px; font-family:monospace; font-size:14px; color:#10b981; word-break:break-all; }}
    .footer {{ padding:20px 32px; border-top:1px solid #1e2530; }}
    .footer p {{ color:#475569; font-size:12px; margin:0; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header">
      <div class="logo">🎉 Your API Key is Ready</div>
    </div>
    <div class="body">
      <h2>Account activated, {username}!</h2>
      <p>Here is your API key. Keep it safe — it provides full access to your account.</p>
      <div class="key-box">{api_key}</div>
      <p style="margin-top:20px;">Use it in any request:<br>
      <code style="color:#a5f3fc;font-size:13px;">X-API-Key: {api_key}</code></p>
      <p>Start compressing at <a href="{settings.frontend_url}" style="color:#6366f1">{settings.frontend_url}</a></p>
    </div>
    <div class="footer">
      <p>Never share this key. You can rotate it anytime from your dashboard.</p>
    </div>
  </div>
</body>
</html>"""
    return await send_email(email, f"Your TokensTransfer API Key ⚡", html)
