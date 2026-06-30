"""
招聘JD采集器
从招聘平台采集AI相关岗位JD，提取结构化信息
"""
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from sqlalchemy.orm import Session
from app.models import JobDescription

logger = logging.getLogger(__name__)

# 搜索关键词
AI_KEYWORDS = [
    "AI工程师", "LLM", "RAG", "NLP", "Agent", "大模型",
    "深度学习", "机器学习", "AIGC", "Prompt Engineer",
]


class JDCollector:
    """招聘JD采集器"""

    def __init__(self, db: Session):
        self.db = db

    async def collect_all(self) -> int:
        """执行全量采集（多平台）"""
        total = 0
        # 目前使用模拟数据 + 通用爬取框架
        # 实际使用时需要根据目标平台定制爬虫
        # 这里提供一个通用的采集接口
        total += await self._collect_from_generic_search()
        self.db.commit()
        logger.info(f"[JD采集] 本次共采集 {total} 条JD")
        return total

    async def _collect_from_generic_search(self) -> int:
        """
        通用搜索采集（示例框架）
        实际部署时可替换为具体平台的API或爬虫
        """
        count = 0
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }

        # 这里使用示例数据结构
        # 实际部署时替换为真实招聘平台请求
        sample_jds = self._get_sample_jds()

        for jd_data in sample_jds:
            # 去重检查
            existing = (
                self.db.query(JobDescription)
                .filter(
                    JobDescription.title == jd_data["title"],
                    JobDescription.company == jd_data["company"],
                )
                .first()
            )
            if existing:
                continue

            jd = JobDescription(
                title=jd_data["title"],
                company=jd_data["company"],
                salary_range=jd_data.get("salary_range", ""),
                skill_requirements=json.dumps(jd_data.get("skills", []), ensure_ascii=False),
                experience_requirement=jd_data.get("experience", ""),
                platform=jd_data.get("platform", "sample"),
                url=jd_data.get("url", ""),
            )
            self.db.add(jd)
            count += 1

        return count

    def cleanup_old_jds(self, days: int = 90) -> int:
        """清理超过N天的旧JD"""
        threshold = datetime.now() - timedelta(days=days)
        old_jds = (
            self.db.query(JobDescription)
            .filter(JobDescription.collected_at < threshold)
            .all()
        )
        count = len(old_jds)
        for jd in old_jds:
            self.db.delete(jd)
        self.db.commit()
        logger.info(f"[JD采集] 清理 {count} 条过期JD（>{days}天）")
        return count

    def get_skill_frequency(self, top_n: int = 30) -> list[dict]:
        """统计JD中技能出现频率"""
        jds = self.db.query(JobDescription).all()
        freq: dict[str, int] = {}

        for jd in jds:
            try:
                skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                skills = []
            for skill in skills:
                skill = skill.strip()
                if skill:
                    freq[skill] = freq.get(skill, 0) + 1

        sorted_skills = sorted(freq.items(), key=lambda x: x[1], reverse=True)
        return [
            {"skill": s, "count": c, "ratio": round(c / max(len(jds), 1), 3)}
            for s, c in sorted_skills[:top_n]
        ]

    def get_salary_distribution(self) -> dict:
        """统计薪资分布"""
        jds = self.db.query(JobDescription).filter(
            JobDescription.salary_range.isnot(None),
            JobDescription.salary_range != "",
        ).all()

        ranges = {"10k以下": 0, "10k-20k": 0, "20k-30k": 0,
                  "30k-50k": 0, "50k以上": 0}

        for jd in jds:
            avg = self._parse_salary_avg(jd.salary_range)
            if avg is None:
                continue
            if avg < 10:
                ranges["10k以下"] += 1
            elif avg < 20:
                ranges["10k-20k"] += 1
            elif avg < 30:
                ranges["20k-30k"] += 1
            elif avg < 50:
                ranges["30k-50k"] += 1
            else:
                ranges["50k以上"] += 1

        return ranges

    def _parse_salary_avg(self, salary_range: str) -> Optional[float]:
        """解析薪资范围，返回平均值（k）"""
        if not salary_range:
            return None
        # 匹配 "25k-40k", "25-40K", "25K~40K" 等格式
        match = re.search(r'(\d+)[kK]?\s*[-~至]\s*(\d+)[kK]?', salary_range)
        if match:
            low = float(match.group(1))
            high = float(match.group(2))
            return (low + high) / 2
        return None

    def _get_sample_jds(self) -> list[dict]:
        """
        示例JD数据（用于开发和测试）
        实际部署时替换为真实采集逻辑
        """
        return [
            {
                "title": "AI工程师-大模型方向",
                "company": "某互联网大厂",
                "salary_range": "30k-50k",
                "skills": ["Python", "PyTorch", "LangChain", "RAG", "LLM", "向量数据库", "FastAPI"],
                "experience": "3-5年",
                "platform": "sample",
            },
            {
                "title": "NLP算法工程师",
                "company": "某AI创业公司",
                "salary_range": "25k-40k",
                "skills": ["Python", "Transformers", "BERT", "GPT", "微调", "LoRA", "RAG"],
                "experience": "2-4年",
                "platform": "sample",
            },
            {
                "title": "AI Agent开发工程师",
                "company": "某科技公司",
                "salary_range": "35k-55k",
                "skills": ["Python", "LangChain", "Agent", "Tool Calling", "RAG", "多模态", "MCP"],
                "experience": "3-5年",
                "platform": "sample",
            },
            {
                "title": "LLM推理优化工程师",
                "company": "某芯片公司",
                "salary_range": "40k-70k",
                "skills": ["CUDA", "vLLM", "TensorRT", "量化", "KV Cache", "C++", "Python"],
                "experience": "3-5年",
                "platform": "sample",
            },
            {
                "title": "AIGC应用开发",
                "company": "某媒体集团",
                "salary_range": "20k-35k",
                "skills": ["Python", "Stable Diffusion", "ComfyUI", "LLM", "多模态", "API开发"],
                "experience": "1-3年",
                "platform": "sample",
            },
            {
                "title": "RAG系统架构师",
                "company": "某金融科技公司",
                "salary_range": "45k-65k",
                "skills": ["RAG", "向量数据库", "Elasticsearch", "LangChain", "知识图谱", "Python", "分布式"],
                "experience": "5年以上",
                "platform": "sample",
            },
        ]
