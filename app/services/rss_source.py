"""
通用RSS采集器
支持配置多个RSS源，含增量采集（基于ETag/时间戳）
"""
import feedparser
from datetime import datetime
from typing import List
from sqlalchemy.orm import Session

from app.models import Article, Source

# 预设RSS源
DEFAULT_RSS_SOURCES = [
    {"name": "LangChain Blog", "url": "https://blog.langchain.dev/rss/", "type": "rss"},
    {"name": "OpenAI Blog", "url": "https://openai.com/blog/rss.xml", "type": "rss"},
    {"name": "HuggingFace Blog", "url": "https://huggingface.co/blog/feed.xml", "type": "rss"},
    {"name": "机器之心", "url": "https://www.jiqizhixin.com/rss", "type": "rss"},
    {"name": "量子位", "url": "https://www.qbitai.com/feed", "type": "rss"},
    {"name": "MIT Tech Review AI", "url": "https://www.technologyreview.com/topic/artificial-intelligence/feed", "type": "rss"},
]


class RSSCollector:
    """通用RSS采集器"""

    def __init__(self, db: Session):
        self.db = db

    async def collect(self, source: Source) -> List[Article]:
        """采集指定RSS源"""
        new_articles = []

        try:
            # 使用增量采集：传入ETag和Last-Modified
            kwargs = {}
            if source.last_etag:
                kwargs["etag"] = source.last_etag

            feed = feedparser.parse(source.url, **kwargs)

            # 304 Not Modified：无新内容
            if hasattr(feed, "status") and feed.status == 304:
                return []

            # 保存新的ETag用于下次增量采集
            if hasattr(feed, "etag"):
                source.last_etag = feed.etag

            for entry in feed.entries[:30]:  # 每个源最多取30条
                title = entry.get("title", "")
                summary = entry.get("summary", entry.get("description", ""))
                link = entry.get("link", "")

                if not title or not link:
                    continue

                # 清理HTML标签
                summary = self._clean_html(summary)[:3000]

                # 解析发布时间
                pub_date = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    try:
                        pub_date = datetime(*entry.published_parsed[:6])
                    except Exception:
                        pub_date = None

                # 判断语言
                language = "zh" if any("\u4e00" <= c <= "\u9fff" for c in title) else "en"

                article = self._save_article(
                    title=title,
                    summary=summary,
                    url=link,
                    source=source.name,
                    published_at=pub_date,
                    language=language,
                )
                if article:
                    new_articles.append(article)

        except Exception as e:
            print(f"[RSS] {source.name} 采集失败: {e}")

        return new_articles

    def _clean_html(self, text: str) -> str:
        """简单清理HTML标签"""
        if not text:
            return ""
        import re
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def _save_article(self, title, summary, url, source, published_at=None, language="en") -> Article | None:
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
            language=language,
        )
        self.db.add(article)
        self.db.commit()
        self.db.refresh(article)
        return article


def seed_default_sources(db: Session):
    """初始化默认RSS信源到数据库"""
    for src in DEFAULT_RSS_SOURCES:
        existing = db.query(Source).filter(Source.url == src["url"]).first()
        if not existing:
            source = Source(
                name=src["name"],
                source_type=src["type"],
                url=src["url"],
                enabled=True,
                collect_frequency="daily",
            )
            db.add(source)

    # 添加默认的arXiv和HuggingFace源
    defaults = [
        {"name": "arXiv AI", "source_type": "arxiv", "url": "https://arxiv.org", "enabled": True},
        {"name": "HuggingFace Daily Papers", "source_type": "hf", "url": "https://huggingface.co/papers", "enabled": True},
        {"name": "GitHub Trending AI", "source_type": "github", "url": "https://github.com/trending", "enabled": True},
    ]
    for d in defaults:
        existing = db.query(Source).filter(Source.name == d["name"]).first()
        if not existing:
            db.add(Source(**d, collect_frequency="daily"))

    db.commit()
    print("[信源] 默认信源已初始化")
