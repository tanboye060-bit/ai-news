"""浏览器插件保存API（Webhook）"""
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.config import settings

router = APIRouter()


class SaveArticleInput(BaseModel):
    url: str
    title: str
    note: str = ""
    tags: list[str] = []


async def verify_token(x_webhook_token: str = Header(...)):
    """简单Token鉴权"""
    if x_webhook_token != settings.WEBHOOK_TOKEN:
        raise HTTPException(status_code=403, detail="Invalid webhook token")


@router.post("/save-article", dependencies=[Depends(verify_token)])
async def save_article(data: SaveArticleInput, db: Session = Depends(get_db)):
    """接收浏览器插件推送的文章数据"""
    import httpx
    from bs4 import BeautifulSoup
    from datetime import datetime
    from app.models import Article

    # 检查URL是否已存在
    existing = db.query(Article).filter(Article.url == data.url).first()
    if existing:
        return {"ok": True, "message": "文章已存在", "article_id": existing.id}

    # 抓取页面内容
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(data.url, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            # 提取正文（移除script/style）
            for tag in soup(["script", "style", "nav", "header", "footer"]):
                tag.decompose()
            body_text = soup.get_text(separator="\n", strip=True)[:5000]

            # 提取摘要（meta description或前500字）
            meta = soup.find("meta", attrs={"name": "description"})
            summary = meta["content"] if meta and meta.get("content") else body_text[:500]
    except Exception as e:
        summary = data.note or "（内容抓取失败）"
        body_text = ""

    article = Article(
        title=data.title,
        summary=summary,
        url=data.url,
        source="browser_extension",
        published_at=datetime.now(),
        collected_at=datetime.now(),
    )
    db.add(article)
    db.commit()
    db.refresh(article)

    # 如果有备注，作为笔记保存
    if data.note:
        from app.services.bookmark import BookmarkService
        svc = BookmarkService(db)
        svc.add_note(article.id, data.note)

    return {"ok": True, "article_id": article.id, "message": "文章已保存"}
