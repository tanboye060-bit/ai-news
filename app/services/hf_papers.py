"""
HuggingFace Daily Papers采集器
采集HuggingFace每日精选论文
"""
import httpx
from datetime import datetime
from typing import List
from sqlalchemy.orm import Session

from app.models import Article, Source

HF_PAPERS_API = "https://huggingface.co/api/daily_papers"


class HuggingFacePapersCollector:
    """HuggingFace Daily Papers采集器"""

    def __init__(self, db: Session):
        self.db = db

    async def collect(self, source: Source) -> List[Article]:
        """采集HuggingFace每日论文"""
        new_articles = []

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(HF_PAPERS_API, headers={"User-Agent": "Mozilla/5.0"})
                resp.raise_for_status()
                papers = resp.json()

            for paper in papers[:20]:  # 最多取20篇
                title = paper.get("title", "")
                summary = paper.get("summary", paper.get("abstract", ""))
                paper_id = paper.get("id", paper.get("paperId", ""))
                url = f"https://huggingface.co/papers/{paper_id}" if paper_id else ""

                if not title or not url:
                    continue

                article = self._save_article(
                    title=title,
                    summary=summary[:3000],
                    url=url,
                    source="huggingface",
                )
                if article:
                    new_articles.append(article)

        except Exception as e:
            print(f"[HuggingFace] 采集失败: {e}")

        return new_articles

    def _save_article(self, title, summary, url, source, published_at=None) -> Article | None:
        if self.db.query(Article).filter(Article.url == url).first():
            return None
        if not title.strip():
            return None

        article = Article(
            title=title[:500],
            summary=summary[:5000],
            url=url[:1000],
            source=source,
            published_at=published_at or datetime.now(),
            collected_at=datetime.now(),
            language="en",
        )
        self.db.add(article)
        self.db.commit()
        self.db.refresh(article)
        return article
