"""
配置管理模块
从环境变量/.env读取所有配置（LLM密钥、邮件、信源等）
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 文件
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    """全局配置类"""

    # 应用配置
    APP_NAME: str = "AI技术情报系统"
    APP_HOST: str = os.getenv("APP_HOST", "0.0.0.0")
    APP_PORT: int = int(os.getenv("APP_PORT", "8000"))
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "ai-news-intel-secret-key-change-me")

    # 数据库配置
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'data' / 'ai_news.db'}")
    BACKUP_DIR: Path = BASE_DIR / "data" / "backups"
    EXPORT_DIR: Path = BASE_DIR / "data" / "exports"
    BACKUP_RETENTION_DAYS: int = 7

    # LLM配置（支持多模型切换）
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "qwen")  # openai / qwen / deepseek / ollama
    LLM_MODEL: str = os.getenv("LLM_MODEL", "qwen/qwen-max")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_API_BASE: str = os.getenv("LLM_API_BASE", "")  # 自定义API地址（Ollama等）
    LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0.3"))
    LLM_MAX_TOKENS: int = int(os.getenv("LLM_MAX_TOKENS", "4096"))
    LLM_TIMEOUT: int = int(os.getenv("LLM_TIMEOUT", "120"))
    LLM_COST_THRESHOLD: float = float(os.getenv("LLM_COST_THRESHOLD", "100.0"))  # 月费用预警阈值（元）

    # 多模型API Key配置（支持不同模型使用不同密钥）
    QWEN_API_KEY: str = os.getenv("QWEN_API_KEY", "")
    QWEN_API_BASE: str = os.getenv("QWEN_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_API_BASE: str = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1")

    # 邮件配置（SMTP）
    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.163.com")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "465"))
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
    EMAIL_RECIPIENT: str = os.getenv("EMAIL_RECIPIENT", "")  # 接收邮件的地址

    # 定时任务配置
    COLLECT_HOUR: int = int(os.getenv("COLLECT_HOUR", "8"))  # 每日采集时间（时）
    COLLECT_MINUTE: int = int(os.getenv("COLLECT_MINUTE", "0"))
    DIGEST_HOUR: int = int(os.getenv("DIGEST_HOUR", "9"))  # 每日摘要推送时间（时）
    DIGEST_MINUTE: int = int(os.getenv("DIGEST_MINUTE", "0"))
    BACKUP_HOUR: int = int(os.getenv("BACKUP_HOUR", "2"))  # 每日备份时间（时）

    # 告警配置
    ALERT_ENABLED: bool = os.getenv("ALERT_ENABLED", "true").lower() == "true"
    ALERT_COOLDOWN_HOURS: int = int(os.getenv("ALERT_COOLDOWN_HOURS", "24"))  # 同痛点告警冷却时间

    # 浏览器插件API鉴权Token
    WEBHOOK_TOKEN: str = os.getenv("WEBHOOK_TOKEN", "ai-news-webhook-token-change-me")

    # 语义搜索配置
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

    # 数据文件路径
    PAIN_POINTS_FILE: Path = BASE_DIR / "data" / "pain_points.yaml"
    TOOLS_REGISTRY_FILE: Path = BASE_DIR / "data" / "tools_registry.yaml"

    def __init__(self):
        # 确保目录存在
        self.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        self.EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)


settings = Settings()
