"""文章CRUD与检索API"""
import re
from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session

from app.database import get_db, templates

router = APIRouter()


def smart_truncate(text: str, max_len: int = 200) -> str:
    """按句子边界智能截取，而非固定长度截取"""
    if not text or len(text) <= max_len:
        return text or ""
    # 尝试按句号/换行截取
    truncated = text[:max_len]
    for sep in ['\u3002', '\n', '. ', '，', ', ']:
        idx = truncated.rfind(sep)
        if idx > max_len * 0.5:
            return truncated[:idx + len(sep)].strip()
    return truncated.rstrip() + '...'


@router.post("/{article_id}/ai-summary")
async def generate_ai_summary(article_id: int, db: Session = Depends(get_db)):
    """ LLM为文章生成精炼摘要（2-3句）"""
    from app.models import Article, Analysis
    from app.services.llm_client import LLMClient

    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        return {"error": "文章不存在"}

    # 已缓存直接返回
    if article.ai_summary:
        return {"ai_summary": article.ai_summary}

    # 获取分析结果作为上下文
    analysis = db.query(Analysis).filter(Analysis.article_id == article_id).first()
    context = ""
    if analysis:
        context = f"\nAI分析：{analysis.core_solution or ''}\n成熟度：{analysis.maturity_level or ''}\n预期收益：{analysis.expected_benefit or ''}"

    prompt = f"""请为以下技术文章生成一份精炼的中文摘要（2-3句话，100字以内）。
摘要应包含：1.核心技术是什么 2.解决什么问题 3.关键价值或亮点。

标题：{article.title}
原文摘要：{(article.summary or '')[:500]}
{context}"""

    llm = LLMClient(db)
    try:
        summary = await llm.call_llm(prompt, purpose="summary")
        # 清理并截断
        summary = summary.strip().replace('\n', ' ')
        if len(summary) > 300:
            summary = smart_truncate(summary, 300)
        article.ai_summary = summary
        db.commit()
        return {"ai_summary": summary}
    except Exception as e:
        return {"error": f"生成失败: {e}"}


@router.get("/")
async def list_articles(
    request: Request,
    page: int = 1,
    page_size: int = 20,
    pain_point: str = "",
    maturity: str = "",
    q: str = "",
    db: Session = Depends(get_db),
):
    """文章列表页（支持分页、筛选、搜索）"""
    from app.models import Article, Analysis

    query = db.query(Article).order_by(Article.collected_at.desc())

    # 关键词搜索
    if q:
        query = query.filter(
            Article.title.contains(q) | Article.summary.contains(q)
        )

    # 痛点筛选
    if pain_point:
        analysis_ids = (
            db.query(Analysis.article_id)
            .filter(Analysis.matched_pain_points.contains(pain_point))
            .subquery()
        )
        query = query.filter(Article.id.in_(analysis_ids))

    # 成熟度筛选
    if maturity:
        analysis_ids = (
            db.query(Analysis.article_id)
            .filter(Analysis.maturity_level.contains(maturity))
            .subquery()
        )
        query = query.filter(Article.id.in_(analysis_ids))

    total = query.count()
    articles = query.offset((page - 1) * page_size).limit(page_size).all()

    # 获取所有痛点列表
    from app.models import PainPoint
    all_pps = db.query(PainPoint).all()
    pain_points = [pp.name for pp in all_pps]

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "articles": articles,
            "page": page,
            "total_pages": max(1, (total + page_size - 1) // page_size),
            "total": total,
            "q": q,
            "pain_point": pain_point,
            "maturity": maturity,
            "pain_points": pain_points,
        },
    )


@router.get("/{article_id}")
async def article_detail(article_id: int, request: Request, db: Session = Depends(get_db)):
    """文章详情页"""
    from app.models import Article, Analysis

    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "文章不存在"}, status_code=404)

    analysis = db.query(Analysis).filter(Analysis.article_id == article_id).first()

    return templates.TemplateResponse(
        request, "article.html", {"article": article, "analysis": analysis}
    )
