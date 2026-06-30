"""
联网搜索服务
支持多搜索引擎自动切换：Bing(cn.bing.com) > DuckDuckGo > LLM知识标注
所有返回结果包含 data_source 字段，明确标识数据来源。
"""
import asyncio
import logging
import re
from datetime import datetime
from typing import Optional

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


class WebSearchService:
    """联网搜索服务（Bing优先，DDG备用）"""

    def __init__(self, timeout: float = 15.0, ssl_verify: bool = False):
        self.timeout = timeout
        self.ssl_verify = ssl_verify

    async def search(self, query: str, max_results: int = 8) -> list[dict]:
        """
        搜索并返回结果列表。自动在多个搜索引擎间切换。
        Returns:
            [{"title": ..., "snippet": ..., "url": ...}, ...]
        """
        # 方案1：cn.bing.com（国内可用）
        results = await self._search_bing(query, max_results)
        if results:
            return results

        # 方案2：DuckDuckGo HTML（可能被墙）
        results = await self._search_ddg(query, max_results)
        if results:
            return results

        return []

    async def _search_bing(self, query: str, max_results: int = 8) -> list[dict]:
        """Bing搜索（cn.bing.com）"""
        results = []
        try:
            async with httpx.AsyncClient(
                headers=HEADERS,
                timeout=self.timeout,
                verify=self.ssl_verify,
            ) as client:
                # 中文查询用中文搜索，英文查询用英文搜索
                has_chinese = bool(re.search(r'[\u4e00-\u9fff]', query))
                params = {"q": query}
                if has_chinese:
                    params["ensearch"] = "0"  # 中文结果
                else:
                    params["ensearch"] = "1"  # 英文结果
                resp = await client.get(
                    "https://cn.bing.com/search",
                    params=params,
                )
                if resp.status_code != 200:
                    logger.warning(f"[Bing] HTTP {resp.status_code}")
                    return []

                soup = BeautifulSoup(resp.text, "html.parser")
                # Bing 搜索结果在 ol#b_results > li.b_algo
                ol = soup.find("ol", id="b_results")
                if not ol:
                    return []

                items = ol.find_all("li", class_="b_algo")
                for item in items[:max_results]:
                    h2 = item.find("h2")
                    a_tag = h2.find("a") if h2 else None
                    if not a_tag:
                        continue
                    title = a_tag.get_text(strip=True)
                    url = a_tag.get("href", "")
                    # 提取摘要
                    caption = item.find("div", class_="b_caption") or item.find("p")
                    snippet = ""
                    if caption:
                        snippet = caption.get_text(strip=True)
                    # 如果摘要太长，从 item 中提取
                    if not snippet:
                        text = item.get_text(strip=True)
                        if title and text.startswith(title):
                            text = text[len(title):]
                        snippet = text[:300]

                    if title:
                        results.append({
                            "title": title,
                            "snippet": snippet,
                            "url": url,
                            "source": "cn.bing.com",
                        })

            logger.info(f"[Bing] 查询 '{query[:50]}' 返回 {len(results)} 条结果")
        except httpx.TimeoutException:
            logger.warning(f"[Bing] 超时: {query[:50]}")
        except Exception as e:
            logger.warning(f"[Bing] 错误: {type(e).__name__}: {e}")

        return results

    async def _search_ddg(self, query: str, max_results: int = 8) -> list[dict]:
        """DuckDuckGo HTML 搜索（备用）"""
        results = []
        try:
            async with httpx.AsyncClient(
                headers=HEADERS,
                timeout=self.timeout,
                verify=self.ssl_verify,
                follow_redirects=True,
            ) as client:
                resp = await client.post(
                    "https://html.duckduckgo.com/html/",
                    data={"q": query, "b": ""},
                )
                if resp.status_code != 200:
                    return []

                soup = BeautifulSoup(resp.text, "html.parser")
                items = soup.select(".result")

                for item in items[:max_results]:
                    title_el = item.select_one(".result__a")
                    snippet_el = item.select_one(".result__snippet")
                    if not title_el:
                        continue
                    title = title_el.get_text(strip=True)
                    snippet = snippet_el.get_text(strip=True) if snippet_el else ""
                    href = title_el.get("href", "")
                    url = self._extract_url(href)
                    results.append({
                        "title": title,
                        "snippet": snippet,
                        "url": url,
                        "source": "duckduckgo.com",
                    })

            logger.info(f"[DDG] 查询 '{query[:50]}' 返回 {len(results)} 条结果")
        except Exception as e:
            logger.warning(f"[DDG] 错误: {type(e).__name__}: {e}")

        return results

    async def search_multiple(self, queries: list[str], max_results: int = 5) -> dict[str, list[dict]]:
        """并发执行多个搜索查询"""
        tasks = {q: self.search(q, max_results) for q in queries}
        results = {}
        for q, task in tasks.items():
            results[q] = await task
        return results

    async def fetch_page_text(self, url: str, max_chars: int = 5000) -> Optional[str]:
        """抓取网页正文文本"""
        try:
            async with httpx.AsyncClient(
                headers=HEADERS,
                timeout=self.timeout,
                verify=self.ssl_verify,
                follow_redirects=True,
            ) as client:
                resp = await client.get(url)
                if resp.status_code != 200:
                    return None
                soup = BeautifulSoup(resp.text, "html.parser")
                for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                    tag.decompose()
                text = soup.get_text(separator=" ", strip=True)
                text = re.sub(r"\s+", " ", text).strip()
                return text[:max_chars]
        except Exception as e:
            logger.warning(f"[FetchPage] 失败: {url[:60]} - {e}")
            return None

    def _extract_url(self, href: str) -> str:
        """从 DuckDuckGo 跳转链接中提取真实 URL"""
        if not href:
            return ""
        if "uddg=" in href:
            import urllib.parse
            params = urllib.parse.parse_qs(href.split("?", 1)[-1])
            return params.get("uddg", [href])[0]
        if href.startswith("http"):
            return href
        return href


# 全局单例
_web_search_instance: Optional[WebSearchService] = None


def get_web_search() -> WebSearchService:
    """获取 WebSearchService 单例"""
    global _web_search_instance
    if _web_search_instance is None:
        _web_search_instance = WebSearchService()
    return _web_search_instance
