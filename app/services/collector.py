"""
信源采集调度器
统一管理所有采集器的执行，支持增量采集和断点续采
"""
import asyncio
from datetime import datetime
from typing import List
from sqlalchemy.orm import Session

from app.models import Article, Source


class CollectorService:
    """采集调度器"""

    def __init__(self, db: Session):
        self.db = db

    async def collect_all(self) -> List[Article]:
        """执行所有已启用信源的采集，返回新采集的文章列表"""
        sources = self.db.query(Source).filter(Source.enabled == True).all()
        all_new_articles = []

        for source in sources:
            try:
                new_articles = await self._collect_source(source)
                all_new_articles.extend(new_articles)
                source.last_collected_at = datetime.now()
                self.db.commit()
                print(f"[采集] {source.name}: 新增 {len(new_articles)} 篇")
            except Exception as e:
                print(f"[采集错误] {source.name}: {e}")

        return all_new_articles

    async def _collect_source(self, source: Source) -> List[Article]:
        """根据信源类型分发到对应采集器"""
        if source.source_type == "arxiv":
            from app.services.arxiv_source import ArxivCollector
            collector = ArxivCollector(self.db)
            return await collector.collect(source)

        elif source.source_type == "hf":
            from app.services.hf_papers import HuggingFacePapersCollector
            collector = HuggingFacePapersCollector(self.db)
            return await collector.collect(source)

        elif source.source_type == "github":
            from app.services.github_trending import GitHubTrendingCollector
            collector = GitHubTrendingCollector(self.db)
            return await collector.collect(source)

        elif source.source_type == "rss":
            from app.services.rss_source import RSSCollector
            collector = RSSCollector(self.db)
            return await collector.collect(source)

        else:
            print(f"[采集] 未知信源类型: {source.source_type}")
            return []

    def _is_duplicate(self, url: str) -> bool:
        """检查URL是否已存在"""
        return self.db.query(Article).filter(Article.url == url).first() is not None

    def _save_article(self, title: str, summary: str, url: str, source: str,
                      published_at: datetime = None, language: str = "en") -> Article | None:
        """保存文章（自动去重、校验）"""
        # 去重
        if self._is_duplicate(url):
            return None

        # 完整性校验
        if not title or not title.strip():
            return None
        if not summary:
            summary = ""

        article = Article(
            title=title.strip()[:500],
            summary=summary.strip()[:5000],
            url=url.strip()[:1000],
            source=source,
            published_at=published_at or datetime.now(),
            collected_at=datetime.now(),
            language=language,
        )
        self.db.add(article)
        self.db.commit()
        self.db.refresh(article)
        return article
