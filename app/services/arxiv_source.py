"""
arXiv采集器
通过arXiv API按关键词搜索最新论文，按痛点关键词过滤
"""
import httpx
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import List
from sqlalchemy.orm import Session

from app.models import Article, Source

# arXiv API端点
ARXIV_API_URL = "https://export.arxiv.org/api/query"


class ArxivCollector:
    """arXiv论文采集器"""

    def __init__(self, db: Session):
        self.db = db

    async def collect(self, source: Source) -> List[Article]:
        """采集arXiv最新论文"""
        new_articles = []

        # 从痛点配置中提取搜索关键词
        keywords = self._get_search_keywords()
        if not keywords:
            keywords = ["large language model", "RAG", "LLM agent", "model inference optimization"]

        for keyword in keywords[:5]:  # 每次最多搜5个关键词，避免API限流
            try:
                articles = await self._search_arxiv(keyword, max_results=10)
                new_articles.extend(articles)
            except Exception as e:
                print(f"[arXiv] 搜索 '{keyword}' 失败: {e}")

        return new_articles

    async def _search_arxiv(self, query: str, max_results: int = 10) -> List[Article]:
        """搜索arXiv论文"""
        params = {
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": max_results,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(ARXIV_API_URL, params=params)
            resp.raise_for_status()

        return self._parse_response(resp.text)

    def _parse_response(self, xml_text: str) -> List[Article]:
        """解析arXiv API的XML响应"""
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(xml_text)
        articles = []

        for entry in root.findall("atom:entry", ns):
            title = entry.find("atom:title", ns)
            summary = entry.find("atom:summary", ns)
            published = entry.find("atom:published", ns)

            if title is None or summary is None:
                continue

            title_text = " ".join(title.text.strip().split())
            summary_text = " ".join(summary.text.strip().split())

            # 获取论文链接
            url = ""
            for link in entry.findall("atom:link", ns):
                if link.get("type") == "text/html":
                    url = link.get("href", "")
                    break
            if not url:
                # 使用id作为URL
                id_elem = entry.find("atom:id", ns)
                url = id_elem.text if id_elem is not None else ""

            if not url:
                continue

            # 解析发布时间
            pub_date = None
            if published is not None and published.text:
                try:
                    pub_date = datetime.fromisoformat(published.text.replace("Z", "+00:00"))
                except ValueError:
                    pub_date = datetime.now()

            # 保存到数据库
            article = self._save_article(
                title=title_text,
                summary=summary_text[:3000],
                url=url,
                source="arxiv",
                published_at=pub_date,
            )
            if article:
                articles.append(article)

        return articles

    def _save_article(self, title, summary, url, source, published_at=None) -> Article | None:
        """保存文章（去重+校验）"""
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

    def _get_search_keywords(self) -> List[str]:
        """从痛点配置中提取搜索关键词"""
        import yaml
        from pathlib import Path
        from app.config import settings

        try:
            with open(settings.PAIN_POINTS_FILE, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)

            keywords = set()
            for pp in data.get("pain_points", []):
                for kw in pp.get("keywords", [])[:3]:  # 每个痛点取前3个关键词
                    keywords.add(kw)
            return list(keywords)[:10]  # 最多返回10个
        except Exception:
            return []
