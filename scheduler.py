"""
定时任务调度器
使用APScheduler管理采集、分析、邮件、备份等定时任务
"""
import asyncio
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings


def create_scheduler() -> BackgroundScheduler:
    """创建并配置定时任务调度器"""
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")

    # 每日8:00 采集
    scheduler.add_job(
        func=run_collect_job,
        trigger="cron",
        hour=settings.COLLECT_HOUR,
        minute=settings.COLLECT_MINUTE,
        id="daily_collect",
        name="每日采集",
        max_instances=1,
    )

    # 每日9:00 生成并发送邮件摘要
    scheduler.add_job(
        func=run_digest_job,
        trigger="cron",
        hour=settings.DIGEST_HOUR,
        minute=settings.DIGEST_MINUTE,
        id="daily_digest",
        name="每日摘要推送",
        max_instances=1,
    )

    # 每日凌晨2:00 数据库备份
    scheduler.add_job(
        func=run_backup_job,
        trigger="cron",
        hour=settings.BACKUP_HOUR,
        minute=0,
        id="daily_backup",
        name="每日数据库备份",
        max_instances=1,
    )

    # 每周一 9:30 生成周报
    scheduler.add_job(
        func=run_weekly_report_job,
        trigger="cron",
        day_of_week="mon",
        hour=9,
        minute=30,
        id="weekly_report",
        name="每周周报生成",
        max_instances=1,
    )

    # 每月1日 10:00 生成月报
    scheduler.add_job(
        func=lambda: run_periodic_report_job("monthly"),
        trigger="cron",
        day=1,
        hour=10,
        minute=0,
        id="monthly_report",
        name="每月报告生成",
        max_instances=1,
    )

    # 每季度首月1日 10:30 生成季报
    scheduler.add_job(
        func=lambda: run_periodic_report_job("quarterly"),
        trigger="cron",
        month="1,4,7,10",
        day=1,
        hour=10,
        minute=30,
        id="quarterly_report",
        name="每季度报告生成",
        max_instances=1,
    )

    # 每周日 20:00 采集招聘JD
    scheduler.add_job(
        func=run_jd_collect_job,
        trigger="cron",
        day_of_week="sun",
        hour=20,
        minute=0,
        id="weekly_jd_collect",
        name="每周JD采集",
        max_instances=1,
    )

    return scheduler


# ============================================================
# 定时任务执行函数
# ============================================================

def run_collect_job():
    """执行每日采集+分析任务"""
    print(f"[定时] 开始每日采集 {datetime.now()}")
    asyncio.run(_async_collect_and_analyze())


async def _async_collect_and_analyze():
    from app.database import SessionLocal
    from app.services.collector import CollectorService
    from app.services.analyzer import AnalyzerService
    from app.services.rss_source import seed_default_sources

    db = SessionLocal()
    try:
        # 确保默认信源存在
        seed_default_sources(db)

        # 采集
        collector = CollectorService(db)
        articles = await collector.collect_all()
        print(f"[定时] 采集到 {len(articles)} 篇新文章")

        # 分析
        if articles:
            analyzer = AnalyzerService(db)
            await analyzer.batch_analyze(articles)
            print(f"[定时] 分析完成")
    finally:
        db.close()


def run_digest_job():
    """生成并发送每日摘要邮件"""
    print(f"[定时] 生成每日摘要 {datetime.now()}")
    asyncio.run(_async_send_digest())


async def _async_send_digest():
    from app.database import SessionLocal
    from app.services.analyzer import AnalyzerService
    from app.services.email_sender import EmailSender

    db = SessionLocal()
    try:
        analyzer = AnalyzerService(db)
        digest = await analyzer.generate_daily_digest()
        if digest:
            sender = EmailSender()
            await sender.send_daily_digest(digest)
            print("[定时] 每日摘要邮件已发送")
    finally:
        db.close()


def run_backup_job():
    """执行数据库备份"""
    print(f"[定时] 执行数据库备份 {datetime.now()}")
    from app.services.backup_service import BackupService
    svc = BackupService()
    svc.backup()


def run_weekly_report_job():
    """生成周报"""
    print(f"[定时] 生成周报 {datetime.now()}")
    asyncio.run(_async_weekly_report())


async def _async_weekly_report():
    from app.database import SessionLocal
    from app.career.weekly_report import WeeklyReportGenerator
    db = SessionLocal()
    try:
        gen = WeeklyReportGenerator(db)
        await gen.generate_weekly_report()
    finally:
        db.close()


def run_periodic_report_job(period_type: str):
    """生成周期报告"""
    print(f"[定时] 生成{period_type}报告 {datetime.now()}")
    asyncio.run(_async_periodic_report(period_type))


async def _async_periodic_report(period_type: str):
    from app.database import SessionLocal
    from app.services.report_generator import ReportGenerator
    db = SessionLocal()
    try:
        gen = ReportGenerator(db)
        await gen.generate_report(period_type)
    finally:
        db.close()


def run_jd_collect_job():
    """采集招聘JD"""
    print(f"[定时] 采集招聘JD {datetime.now()}")
    asyncio.run(_async_jd_collect())


async def _async_jd_collect():
    from app.database import SessionLocal
    from app.career.jd_collector import JDCollector
    db = SessionLocal()
    try:
        collector = JDCollector(db)
        await collector.collect()
    finally:
        db.close()
