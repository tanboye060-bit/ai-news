"""
GitHub Trending采集器
采集AI相关Trending仓库
"""
import httpx
from bs4 import BeautifulSoup
from datetime import datetime
from typing import List
from sqlalchemy.orm import Session

from app.models import Article, Source

GITHUB_TRENDING_URL = "https://github.com/trending"


class GitHubTrendingCollector:
    """GitHub Trending采集器"""

    # AI相关的编程语言过滤
    AI_LANGUAGES = {"python", "jupyter-notebook", "rust", "c++"}
    # AI相关关键词
    AI_KEYWORDS = {
        "llm", "gpt", "transformer", "diffusion", "agent", "rag", "embedding",
        "fine-tune", "inference", "langchain", "llama", "chat", "ai", "ml",
        "neural", "model", "tokenizer", "vector", "mcp",
    }

    def __init__(self, db: Session):
        self.db = db

    async def collect(self, source: Source) -> List[Article]:
        """采集GitHub Trending"""
        new_articles = []

        for lang in ["python", ""]:  # Python + 不限语言
            try:
                url = f"{GITHUB_TRENDING_URL}/{lang}" if lang else GITHUB_TRENDING_URL
                async with httpx.AsyncClient(timeout=30) as client:
                    resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
                    resp.raise_for_status()

                articles = self._parse_html(resp.text)
                new_articles.extend(articles)
            except Exception as e:
                print(f"[GitHub Trending] 采集失败 (lang={lang}): {e}")

        return new_articles

    def _parse_html(self, html: str) -> List[Article]:
        """解析GitHub Trending页面"""
        soup = BeautifulSoup(html, "html.parser")
        articles = []

        for repo in soup.select("article.Box-row"):
            # 仓库名
            name_elem = repo.select_one("h2 a")
            if not name_elem:
                continue
            repo_name = name_elem.get_text(strip=True).replace("\n", "").replace(" ", "")
            repo_url = f"https://github.com{name_elem['href']}"

            # 描述
            desc_elem = repo.select_one("p")
            description = desc_elem.get_text(strip=True) if desc_elem else ""

            # 检查是否AI相关
            combined_text = f"{repo_name} {description}".lower()
            if not any(kw in combined_text for kw in self.AI_KEYWORDS):
                continue

            # Star数
            stars_elem = repo.select_one("a.Link--muted.d-inline-block.mr-3")
            stars = 0
            if stars_elem:
                stars_text = stars_elem.get_text(strip=True).replace(",", "")
                try:
                    stars = int(stars_text)
                except ValueError:
                    pass

            # 今日Star
            today_stars_elem = repo.select_one("span.d-inline-block.float-sm-right")
            today_stars = today_stars_elem.get_text(strip=True) if today_stars_elem else ""

            summary = f"{description}\n\n⭐ {stars} Stars | {today_stars}"

            article = self._save_article(
                title=f"[GitHub] {repo_name}",
                summary=summary[:3000],
                url=repo_url,
                source="github_trending",
            )
            if article:
                articles.append(article)

        return articles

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
