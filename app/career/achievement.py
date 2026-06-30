"""
绩效汇报素材沉淀
自动捕获+手动添加，支持生成结构化绩效汇报
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models import (
    Achievement, Analysis, AnalysisFeedback, Article, UserSkill,
)
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)


class AchievementService:
    """绩效素材服务"""

    def __init__(self, db: Session):
        self.db = db
        self.llm = LLMClient(db)

    def auto_capture_achievement(
        self, analysis: Analysis, feedback: AnalysisFeedback,
    ) -> Optional[Achievement]:
        """
        当用户标记分析"准确"且技术方案成熟度为"生产可用"时，
        自动创建绩效素材条目
        """
        if feedback.rating != "accurate":
            return None
        if analysis.maturity_level not in ("生产可用", "production"):
            return None

        article = self.db.query(Article).filter(Article.id == analysis.article_id).first()
        if not article:
            return None

        # 提取关联技术
        try:
            pain_points = json.loads(analysis.matched_pain_points) if analysis.matched_pain_points else []
        except (json.JSONDecodeError, TypeError):
            pain_points = []

        title = f"技术评估: {article.title[:50]}"
        description = (
            f"发现技术：{article.title}\n"
            f"来源：{article.source}（{article.url}）\n"
            f"AI分析结论：{analysis.core_solution or 'N/A'}\n"
            f"成熟度：{analysis.maturity_level}\n"
            f"用户验证：准确（{feedback.comment or '无备注'}）"
        )

        achievement = Achievement(
            title=title,
            description=description,
            related_techs=json.dumps(pain_points, ensure_ascii=False),
            related_article_ids=json.dumps([article.id]),
            business_impact=analysis.expected_benefit or "",
        )
        self.db.add(achievement)
        self.db.commit()
        self.db.refresh(achievement)
        logger.info(f"[绩效素材] 自动捕获: {title}")
        return achievement

    def manual_add_achievement(
        self, title: str, description: str = "",
        impact: str = "", techs: Optional[list] = None,
        article_ids: Optional[list] = None,
    ) -> Achievement:
        """手动添加绩效素材"""
        achievement = Achievement(
            title=title,
            description=description,
            related_techs=json.dumps(techs or [], ensure_ascii=False),
            related_article_ids=json.dumps(article_ids or []),
            business_impact=impact,
        )
        self.db.add(achievement)
        self.db.commit()
        self.db.refresh(achievement)
        return achievement

    def generate_performance_summary(
        self, start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict:
        """
        LLM汇总指定周期内的所有绩效素材
        输出结构化的绩效汇报段落
        """
        if start_date is None:
            start_date = datetime.now() - timedelta(days=90)  # 默认近3个月
        if end_date is None:
            end_date = datetime.now()

        achievements = (
            self.db.query(Achievement)
            .filter(
                Achievement.created_at >= start_date,
                Achievement.created_at <= end_date,
            )
            .order_by(Achievement.created_at.desc())
            .all()
        )

        if not achievements:
            return {
                "summary": "本周期内无绩效素材记录",
                "count": 0,
                "markdown": "",
            }

        # 构建LLM输入
        items = []
        for a in achievements:
            items.append(
                f"- [{a.created_at.strftime('%Y-%m-%d')}] {a.title}\n"
                f"  描述：{a.description or 'N/A'}\n"
                f"  业务影响：{a.business_impact or 'N/A'}"
            )

        prompt = (
            f"以下是我在 {start_date.strftime('%Y-%m-%d')} 至 "
            f"{end_date.strftime('%Y-%m-%d')} 期间的技术发现和验证记录：\n\n"
            + "\n".join(items)
            + "\n\n请帮我生成一份绩效汇报摘要，包含：\n"
            "1. 概述（一段话总结本周期技术探索成果）\n"
            "2. 重要技术发现（按领域分组，每条含：技术名称、发现来源、评估结论、验证结果）\n"
            "3. 业务价值（这些技术发现对业务的潜在影响）\n"
            "4. 下一步建议\n"
            "请用Markdown格式输出。"
        )

        system_prompt = "你是一位技术团队负责人的绩效汇报助手，帮我将技术探索成果整理成结构化的绩效汇报。"

        try:
            import asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    summary = pool.submit(
                        lambda: asyncio.run(self.llm.call_llm(prompt, system_prompt))
                    ).result(timeout=60)
            else:
                summary = loop.run_until_complete(self.llm.call_llm(prompt, system_prompt))
        except Exception as e:
            logger.error(f"[绩效汇总] LLM调用失败: {e}")
            summary = "（LLM汇总失败，请查看原始素材列表）"

        # 同时输出纯Markdown
        md_lines = [
            f"# 绩效汇报 ({start_date.strftime('%Y-%m-%d')} ~ {end_date.strftime('%Y-%m-%d')})\n",
            f"\n**素材总数**: {len(achievements)} 条\n",
            f"\n## AI汇总\n\n{summary}\n",
            "\n## 原始素材列表\n",
        ]
        for a in achievements:
            md_lines.append(f"### {a.title}\n")
            md_lines.append(f"- **时间**: {a.created_at.strftime('%Y-%m-%d')}\n")
            md_lines.append(f"- **描述**: {a.description or 'N/A'}\n")
            md_lines.append(f"- **业务影响**: {a.business_impact or 'N/A'}\n")
            md_lines.append("")

        return {
            "summary": summary,
            "count": len(achievements),
            "markdown": "\n".join(md_lines),
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        }

    def get_achievement_timeline(self, limit: int = 50) -> list[dict]:
        """获取绩效素材时间线"""
        achievements = (
            self.db.query(Achievement)
            .order_by(Achievement.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": a.id,
                "title": a.title,
                "description": a.description,
                "techs": json.loads(a.related_techs) if a.related_techs else [],
                "impact": a.business_impact,
                "date": a.created_at.strftime("%Y-%m-%d"),
            }
            for a in achievements
        ]
