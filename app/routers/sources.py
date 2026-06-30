"""信源管理API"""
import asyncio
from fastapi import APIRouter, Request, Depends, Query, BackgroundTasks
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db, templates, SessionLocal

router = APIRouter()

# 采集任务状态（简单内存跟踪，单实例够用）
_collect_status = {
    "running": False,
    "progress": "",
    "collected": 0,
    "analyzed": 0,
    "error": "",
    "started_at": None,
    "finished_at": None,
}


def _get_collect_status():
    """获取当前采集状态（供外部读取）"""
    return dict(_collect_status)


@router.get("/")
async def list_sources(request: Request, db: Session = Depends(get_db)):
    """信源管理页"""
    from app.models import Source
    sources = db.query(Source).all()
    return templates.TemplateResponse(request, "sources.html", {
        "sources": sources,
        "collect_status": _get_collect_status(),
    })


@router.post("/{source_id}/toggle")
async def toggle_source(
    source_id: int,
    enable: Optional[bool] = None,
    db: Session = Depends(get_db),
):
    """启用/禁用信源"""
    from app.models import Source
    source = db.query(Source).filter(Source.id == source_id).first()
    if source:
        if enable is not None:
            source.enabled = enable
        else:
            source.enabled = not source.enabled
        db.commit()
    return {"ok": True, "enabled": source.enabled if source else None}


@router.post("/collect-now")
async def collect_now(background_tasks: BackgroundTasks):
    """手动触发全量采集+分析（后台执行，立即返回）"""
    if _collect_status["running"]:
        return {"ok": False, "message": "采集任务正在执行中，请稍后再试"}

    background_tasks.add_task(_run_collect_all)
    return {"ok": True, "message": "采集任务已启动"}


@router.post("/{source_id}/collect")
async def collect_single(source_id: int, background_tasks: BackgroundTasks):
    """手动触发单个信源采集"""
    if _collect_status["running"]:
        return {"ok": False, "message": "采集任务正在执行中，请稍后再试"}

    background_tasks.add_task(_run_collect_single, source_id)
    return {"ok": True, "message": f"信源 {source_id} 采集已启动"}


@router.get("/collect-status")
async def collect_status():
    """查询当前采集任务状态"""
    return _get_collect_status()


async def _run_collect_all():
    """后台执行：全量采集+分析"""
    from datetime import datetime
    _collect_status.update(
        running=True, progress="正在启动采集...", collected=0, analyzed=0,
        error="", started_at=datetime.now().isoformat(), finished_at=None,
    )

    db = SessionLocal()
    try:
        # 1) 采集
        _collect_status["progress"] = "正在采集所有信源..."
        from app.services.collector import CollectorService
        collector = CollectorService(db)
        articles = await collector.collect_all()
        _collect_status["collected"] = len(articles)
        _collect_status["progress"] = f"采集完成，共 {len(articles)} 篇新文章。正在分析..."

        # 2) 分析
        if articles:
            from app.services.analyzer import AnalyzerService
            analyzer = AnalyzerService(db)
            await analyzer.batch_analyze(articles)
            _collect_status["analyzed"] = len(articles)

        _collect_status["progress"] = (
            f"全部完成！采集 {len(articles)} 篇，分析 {len(articles)} 篇"
        )
    except Exception as e:
        _collect_status["error"] = str(e)
        _collect_status["progress"] = f"采集出错: {e}"
    finally:
        _collect_status["running"] = False
        _collect_status["finished_at"] = datetime.now().isoformat()
        db.close()


async def _run_collect_single(source_id: int):
    """后台执行：单个信源采集"""
    from datetime import datetime
    _collect_status.update(
        running=True, progress=f"正在采集信源 {source_id}...", collected=0,
        analyzed=0, error="", started_at=datetime.now().isoformat(), finished_at=None,
    )

    db = SessionLocal()
    try:
        from app.models import Source
        source = db.query(Source).filter(Source.id == source_id).first()
        if not source:
            _collect_status["error"] = f"信源 {source_id} 不存在"
            return

        from app.services.collector import CollectorService
        collector = CollectorService(db)
        articles = await collector._collect_source(source)
        source.last_collected_at = datetime.now()
        db.commit()

        _collect_status["collected"] = len(articles)
        _collect_status["progress"] = f"采集完成，共 {len(articles)} 篇新文章。正在分析..."

        if articles:
            from app.services.analyzer import AnalyzerService
            analyzer = AnalyzerService(db)
            await analyzer.batch_analyze(articles)
            _collect_status["analyzed"] = len(articles)

        _collect_status["progress"] = (
            f"完成！采集 {len(articles)} 篇，分析 {len(articles)} 篇"
        )
    except Exception as e:
        _collect_status["error"] = str(e)
        _collect_status["progress"] = f"采集出错: {e}"
    finally:
        _collect_status["running"] = False
        _collect_status["finished_at"] = datetime.now().isoformat()
        db.close()
