"""
LLM智能分析引擎
将采集的文章通过LLM进行结构化分析与痛点映射
"""
import json
import asyncio
from datetime import datetime, timedelta
from typing import List, Optional
from sqlalchemy.orm import Session

from app.models import Article, Analysis, PainPoint
from app.services.llm_client import LLMClient

# 分析Prompt模板
ANALYSIS_SYSTEM_PROMPT = """你是一位资深AI应用工程师，专注于AI技术落地。
请阅读以下技术资料，并严格按JSON格式输出分析结果。
如果该内容无法匹配任何已知业务痛点，则返回 {"relevant": false}。
不要输出任何解释性文字，只返回合法JSON。"""

ANALYSIS_PROMPT_TEMPLATE = """请分析以下技术资料：

标题：{title}
摘要：{summary}
来源：{source}

已知业务痛点列表：
{pain_points_text}

请严格按以下JSON格式输出：
{{
  "relevant": true,
  "matched_pain_points": ["匹配到的痛点ID"],
  "core_solution": "一句话概括该技术如何解决痛点",
  "maturity_level": "论文/Demo/生产可用/行业标准",
  "integration_effort": "<1天/1-3天/1周+/需重构",
  "expected_benefit": "量化或定性描述预期收益",
  "key_risks": ["主要风险点列表"],
  "next_step": "具体的验证建议",
  "source_links": ["相关来源链接"],
  "relevance_score": 0.0-1.0
}}

如果内容不相关，返回：{{"relevant": false}}"""


class AnalyzerService:
    """LLM分析引擎"""

    def __init__(self, db: Session):
        self.db = db
        self.llm = LLMClient(db)

    async def analyze_article(self, article: Article) -> Optional[Analysis]:
        """分析单篇文章"""
        # 跳过已分析的
        existing = self.db.query(Analysis).filter(Analysis.article_id == article.id).first()
        if existing:
            return existing

        # 获取痛点配置
        pain_points = self.db.query(PainPoint).all()
        pain_points_text = self._format_pain_points(pain_points)

        prompt = ANALYSIS_PROMPT_TEMPLATE.format(
            title=article.title,
            summary=article.summary or article.translated_summary or "",
            source=article.source,
            pain_points_text=pain_points_text,
        )

        result = await self.llm.call_llm_json(
            prompt=prompt,
            system_prompt=ANALYSIS_SYSTEM_PROMPT,
            purpose="analysis",
        )

        if not result.get("relevant", False):
            # 标记为已处理（不相关的不创建Analysis）
            article.is_processed = True
            self.db.commit()
            return None

        analysis = Analysis(
            article_id=article.id,
            matched_pain_points=json.dumps(result.get("matched_pain_points", []), ensure_ascii=False),
            core_solution=result.get("core_solution", ""),
            maturity_level=result.get("maturity_level", ""),
            integration_effort=result.get("integration_effort", ""),
            expected_benefit=result.get("expected_benefit", ""),
            key_risks=json.dumps(result.get("key_risks", []), ensure_ascii=False),
            next_step=result.get("next_step", ""),
            source_links=json.dumps(result.get("source_links", []), ensure_ascii=False),
            relevance_score=float(result.get("relevance_score", 0.5)),
            raw_llm_response=json.dumps(result, ensure_ascii=False),
            created_at=datetime.now(),
        )
        self.db.add(analysis)

        article.is_processed = True
        self.db.commit()
        self.db.refresh(analysis)

        # 检查是否需要实时告警
        await self._check_alert(analysis)

        return analysis

    async def batch_analyze(self, articles: List[Article]):
        """批量分析文章，控制API调用频率"""
        for article in articles:
            try:
                await self.analyze_article(article)
                await asyncio.sleep(1)  # 限流：每次调用间隔1秒
            except Exception as e:
                print(f"[分析] 文章 {article.id} 分析失败: {e}")

    async def generate_daily_digest(self) -> Optional[str]:
        """生成每日摘要Top5"""
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        analyses = (
            self.db.query(Analysis)
            .filter(Analysis.created_at >= today)
            .order_by(Analysis.relevance_score.desc())
            .limit(5)
            .all()
        )

        if not analyses:
            return None

        items = []
        for a in analyses:
            article = self.db.query(Article).filter(Article.id == a.article_id).first()
            if article:
                items.append({
                    "title": article.title,
                    "url": article.url,
                    "core_solution": a.core_solution,
                    "maturity": a.maturity_level,
                    "benefit": a.expected_benefit,
                })

        prompt = f"""请基于以下今日Top5技术情报，生成一份简洁的每日摘要（中文，500字以内）：

{json.dumps(items, ensure_ascii=False, indent=2)}

要求：
1. 开头一句话总结今日最重要的发现
2. 分点列出每项情报的核心价值
3. 给出今日最值得优先验证的技术建议
"""
        digest = await self.llm.call_llm(prompt, purpose="report")
        return digest

    async def _check_alert(self, analysis: Analysis):
        """检查是否需要实时告警"""
        try:
            from app.services.alert_service import AlertService
            alert_svc = AlertService(self.db)
            await alert_svc.check_and_alert(analysis)
        except Exception:
            pass  # 告警失败不影响主流程

    def _format_pain_points(self, pain_points: List[PainPoint]) -> str:
        """格式化痛点列表供Prompt使用"""
        if not pain_points:
            return "（暂无痛点配置）"
        lines = []
        for pp in pain_points:
            keywords = json.loads(pp.keywords) if pp.keywords else []
            lines.append(f"- {pp.id}: {pp.name}（关键词：{', '.join(keywords[:5])}）")
        return "\n".join(lines)
