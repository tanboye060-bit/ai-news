"""
FastAPI应用入口
注册路由、模板引擎、静态文件、启动事件
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.database import init_db

# 模板引擎
TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化数据库和工具注册表"""
    print(f"[启动] {settings.APP_NAME} 正在初始化...")
    init_db()

    # 加载工具注册表到数据库
    try:
        from app.database import SessionLocal
        from app.services.mcp_tool_recommender import MCPToolRecommender
        db = SessionLocal()
        try:
            rec = MCPToolRecommender(db)
            rec.load_registry()
            print("[启动] 工具注册表已加载")
        finally:
            db.close()
    except Exception as e:
        print(f"[启动] 工具注册表加载失败（非致命）: {e}")

    # 初始化RSS信源
    try:
        from app.database import SessionLocal
        from app.services.rss_source import seed_default_sources
        db = SessionLocal()
        try:
            seed_default_sources(db)
            print("[启动] 默认信源已初始化")
        finally:
            db.close()
    except Exception as e:
        print(f"[启动] 默认信源初始化失败（非致命）: {e}")

    print(f"[启动] {settings.APP_NAME} 已就绪 → http://{settings.APP_HOST}:{settings.APP_PORT}")
    yield
    print(f"[关闭] {settings.APP_NAME} 正在关闭...")


app = FastAPI(
    title=settings.APP_NAME,
    description="业务痛点驱动的AI技术雷达 - 情报采集、分析、能力评估一体化",
    version="1.0.0",
    lifespan=lifespan,
)


# 静态文件（CSS/JS）
STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ============================================================
# 注册路由（各模块router）
# ============================================================

from app.routers import articles, sources, dashboard, reports, models_api, feedback, exports
from app.routers import career, weekly, tools, bookmarks, webhooks

app.include_router(articles.router, prefix="/articles", tags=["文章"])
app.include_router(sources.router, prefix="/sources", tags=["信源"])
app.include_router(dashboard.router, prefix="/dashboard", tags=["仪表盘"])
app.include_router(reports.router, prefix="/reports", tags=["周期报告"])
app.include_router(models_api.router, prefix="/models", tags=["模型对比"])
app.include_router(feedback.router, prefix="/feedback", tags=["反馈"])
app.include_router(exports.router, prefix="/exports", tags=["导出"])
app.include_router(career.router, prefix="/career", tags=["职业发展"])
app.include_router(weekly.router, prefix="/weekly", tags=["周报"])
app.include_router(tools.router, prefix="/tools", tags=["工具推荐"])
app.include_router(bookmarks.router, prefix="/bookmarks", tags=["收藏笔记"])
app.include_router(webhooks.router, prefix="/webhooks", tags=["Webhook"])


# ============================================================
# 首页路由
# ============================================================

@app.get("/")
async def index(request: Request):
    """首页 - 重定向到文章列表"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/articles")


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok", "app": settings.APP_NAME}
