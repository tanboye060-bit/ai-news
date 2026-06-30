"""
启动脚本：一键启动FastAPI应用 + 定时任务调度器
用法：
  python run.py           # 正常启动（含定时任务）
  python run.py --no-scheduler  # 仅启动Web服务（不启动定时任务）
  python run.py --now     # 立即执行一次采集+分析（然后启动服务）
"""
import sys
import asyncio
import uvicorn

from app.config import settings


def start_scheduler():
    """启动定时任务调度器（在后台线程运行）"""
    from scheduler import create_scheduler
    scheduler = create_scheduler()
    scheduler.start()
    print("[调度器] APScheduler已启动")
    return scheduler


async def run_now():
    """立即执行一次完整的采集+分析流程"""
    print("[手动触发] 开始执行采集+分析...")
    from app.database import SessionLocal
    from app.services.collector import CollectorService
    from app.services.analyzer import AnalyzerService

    db = SessionLocal()
    try:
        collector = CollectorService(db)
        articles = await collector.collect_all()
        print(f"[手动触发] 采集到 {len(articles)} 篇新文章")

        if articles:
            analyzer = AnalyzerService(db)
            await analyzer.batch_analyze(articles)
            print(f"[手动触发] 分析完成")
    finally:
        db.close()
    print("[手动触发] 执行完毕")


def main():
    args = sys.argv[1:]

    # 立即执行模式
    if "--now" in args:
        asyncio.run(run_now())

    # 启动调度器（除非明确禁用）
    scheduler = None
    if "--no-scheduler" not in args:
        scheduler = start_scheduler()

    # 启动FastAPI
    print(f"[启动] {settings.APP_NAME} → http://{settings.APP_HOST}:{settings.APP_PORT}")
    try:
        uvicorn.run(
            "app.main:app",
            host=settings.APP_HOST,
            port=settings.APP_PORT,
            reload=settings.DEBUG,
        )
    finally:
        if scheduler:
            scheduler.shutdown()
            print("[调度器] APScheduler已关闭")


if __name__ == "__main__":
    main()
