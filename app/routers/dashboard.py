"""仪表盘统计API"""
from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db, templates

router = APIRouter()


@router.get("/")
async def dashboard(request: Request, db: Session = Depends(get_db)):
    """仪表盘/统计概览页"""
    from app.models import Article, Analysis, Source, LLMUsage
    from datetime import datetime, timedelta
    import json

    # 基础统计
    total_articles = db.query(func.count(Article.id)).scalar() or 0
    analyzed_count = db.query(func.count(Analysis.id)).scalar() or 0
    total_sources = db.query(func.count(Source.id)).scalar() or 0

    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_count = db.query(func.count(Article.id)).filter(
        Article.collected_at >= today_start
    ).scalar() or 0

    stats = {
        "total_articles": total_articles,
        "analyzed_count": analyzed_count,
        "today_count": today_count,
        "total_sources": total_sources,
    }

    # LLM用量统计（本月）
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    llm_row = (
        db.query(
            func.count(LLMUsage.id),
            func.sum(LLMUsage.total_tokens),
            func.sum(LLMUsage.cost),
        )
        .filter(LLMUsage.called_at >= month_start)
        .first()
    )
    llm_stats = {
        "total_calls": llm_row[0] or 0,
        "total_tokens": llm_row[1] or 0,
        "total_cost": llm_row[2] or 0.0,
    }

    # 痛点分布统计
    pain_point_counter = {}
    maturity_counter = {"论文": 0, "Demo": 0, "生产可用": 0, "行业标准": 0}

    analyses = db.query(Analysis).all()
    for a in analyses:
        if a.matched_pain_points:
            try:
                pps = json.loads(a.matched_pain_points)
                for pp in pps:
                    pain_point_counter[pp] = pain_point_counter.get(pp, 0) + 1
            except (json.JSONDecodeError, TypeError):
                pass
        if a.maturity_level:
            for key in maturity_counter:
                if key in (a.maturity_level or ""):
                    maturity_counter[key] += 1
                    break

    pain_point_labels = list(pain_point_counter.keys())[:10]
    pain_point_values = [pain_point_counter[k] for k in pain_point_labels]
    maturity_labels = list(maturity_counter.keys())
    maturity_values = list(maturity_counter.values())

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "stats": stats,
            "llm_stats": llm_stats,
            "pain_point_labels": pain_point_labels,
            "pain_point_values": pain_point_values,
            "maturity_labels": maturity_labels,
            "maturity_values": maturity_values,
        },
    )
