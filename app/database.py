"""
数据库初始化与会话管理
SQLite + SQLAlchemy，含FTS5全文搜索索引初始化
"""
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from fastapi.templating import Jinja2Templates
from pathlib import Path

from app.config import settings

# 模板引擎（供各router使用）
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

# 创建数据库引擎（SQLite需要check_same_thread=False以支持FastAPI多线程）
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=settings.DEBUG,
)

# 会话工厂
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """SQLAlchemy声明式基类"""
    pass


def get_db():
    """FastAPI依赖注入：获取数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_fts5():
    """初始化FTS5全文搜索虚拟表（仅在首次运行时创建）"""
    with engine.connect() as conn:
        # 检查FTS5表是否已存在
        result = conn.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='article_fts'"
        ))
        if not result.fetchone():
            conn.execute(text("""
                CREATE VIRTUAL TABLE IF NOT EXISTS article_fts USING fts5(
                    article_id,
                    title,
                    summary,
                    translated_summary,
                    analysis_content,
                    tokenize='unicode61'
                )
            """))
            conn.commit()
            print("[FTS5] 全文搜索索引已初始化")


def init_db():
    """创建所有数据表（含FTS5索引）"""
    # 必须先导入所有模型，确保它们注册到 Base.metadata
    from app import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    init_fts5()
    _migrate_add_columns()
    print("[DB] 数据库表已全部就绪")


def _migrate_add_columns():
    """自动给已有表添加缺失的列（SQLite不支持DROP COLUMN，只支持ADD COLUMN）"""
    with engine.connect() as conn:
        # 检查并添加 ai_summary 字段
        result = conn.execute(text("PRAGMA table_info(articles)"))
        columns = {row[1] for row in result}
        if 'ai_summary' not in columns:
            conn.execute(text("ALTER TABLE articles ADD COLUMN ai_summary TEXT"))
            conn.commit()
            print("[DB] 已添加 articles.ai_summary 字段")


# 启用SQLite外键约束
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
