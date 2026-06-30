"""
邮件推送服务
支持每日摘要邮件和实时告警邮件
"""
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

from app.config import settings


class EmailSender:
    """邮件发送服务"""

    def __init__(self):
        self.host = settings.SMTP_HOST
        self.port = settings.SMTP_PORT
        self.user = settings.SMTP_USER
        self.password = settings.SMTP_PASSWORD
        self.use_tls = settings.SMTP_USE_TLS
        self.recipient = settings.EMAIL_RECIPIENT

    async def send_daily_digest(self, digest_content: str):
        """发送每日摘要邮件"""
        subject = f"[AI情报日报] {datetime.now().strftime('%Y-%m-%d')} 技术情报摘要"
        html = self._build_digest_html(digest_content)
        await self._send_email(subject, html)

    async def send_alert(self, subject: str, content: str):
        """发送实时告警邮件"""
        subject = f"[实时告警] {subject}"
        html = self._build_alert_html(content)
        await self._send_email(subject, html)

    async def _send_email(self, subject: str, html_body: str, max_retries: int = 3):
        """发送邮件（含重试机制）"""
        if not self.user or not self.recipient:
            print("[邮件] 未配置SMTP账号或收件人，跳过发送")
            return

        for attempt in range(max_retries):
            try:
                msg = MIMEMultipart("alternative")
                msg["Subject"] = subject
                msg["From"] = self.user
                msg["To"] = self.recipient

                html_part = MIMEText(html_body, "html", "utf-8")
                msg.attach(html_part)

                if self.use_tls:
                    server = smtplib.SMTP_SSL(self.host, self.port)
                else:
                    server = smtplib.SMTP(self.host, self.port)
                    server.starttls()

                server.login(self.user, self.password)
                server.sendmail(self.user, [self.recipient], msg.as_string())
                server.quit()
                print(f"[邮件] 发送成功: {subject}")
                return

            except Exception as e:
                print(f"[邮件] 发送失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    import asyncio
                    await asyncio.sleep(2 ** attempt)

    def _build_digest_html(self, content: str) -> str:
        """构建每日摘要HTML邮件模板"""
        return f"""
        <html>
        <body style="font-family: -apple-system, sans-serif; max-width: 700px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #1a73e8;">AI技术情报日报</h2>
            <p style="color: #666; font-size: 14px;">{datetime.now().strftime('%Y年%m月%d日')}</p>
            <hr style="border: 1px solid #eee;">
            <div style="line-height: 1.8; color: #333; white-space: pre-wrap;">{content}</div>
            <hr style="border: 1px solid #eee;">
            <p style="color: #999; font-size: 12px;">
                此邮件由AI技术情报系统自动生成 |
                <a href="http://localhost:{settings.APP_PORT}" style="color: #1a73e8;">打开系统查看详情</a>
            </p>
        </body>
        </html>
        """

    def _build_alert_html(self, content: str) -> str:
        """构建告警邮件HTML模板"""
        return f"""
        <html>
        <body style="font-family: -apple-system, sans-serif; max-width: 700px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #e8411a;">实时技术告警</h2>
            <p style="color: #666; font-size: 14px;">{datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
            <hr style="border: 1px solid #eee;">
            <div style="line-height: 1.8; color: #333; white-space: pre-wrap;">{content}</div>
            <hr style="border: 1px solid #eee;">
            <p style="color: #999; font-size: 12px;">
                <a href="http://localhost:{settings.APP_PORT}" style="color: #1a73e8;">打开系统查看详情</a>
            </p>
        </body>
        </html>
        """
