"""
周报自动生成
统计本周活动，LLM生成周报内容
"""
import json
import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import (
    WeeklyReport, Article, Analysis, UserSkill,
    Achievement, AnalysisFeedback, Bookmark,
)
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)


class WeeklyReportGenerator:
    """周报生成器"""

    def __init__(self, db: Session):
        self.db = db
        self.llm = LLMClient(db)

    async def generate_weekly_report(
        self, start_date: datetime = None, end_date: datetime = None,
    ) -> WeeklyReport:
        """
        生成周报：
        - 统计本周：阅读文章数、新发现技术数、验证技术数、新增技能点
        - LLM生成周报内容
        """
        if end_date is None:
            end_date = datetime.now()
        if start_date is None:
            # 本周一
            days_since_monday = end_date.weekday()
            start_date = end_date - timedelta(days=days_since_monday)
            start_date = start_date.replace(hour=0, minute=0, second=0, microsecond=0)

        # 统计数据
        stats = self._collect_weekly_stats(start_date, end_date)

        # LLM生成周报
        content = await self._generate_content_with_llm(stats, start_date, end_date)

        # 存入数据库
        report = WeeklyReport(
            start_date=start_date,
            end_date=end_date,
            content=json.dumps(content, ensure_ascii=False),
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)

        logger.info(f"[周报] 已生成: {start_date.strftime('%Y-%m-%d')} ~ {end_date.strftime('%Y-%m-%d')}")
        return report

    def get_latest_report(self) -> dict:
        """获取最新一份周报"""
        report = (
            self.db.query(WeeklyReport)
            .order_by(WeeklyReport.created_at.desc())
            .first()
        )
        if not report:
            return {"content": "暂无周报", "stats": {}}

        try:
            content = json.loads(report.content) if report.content else {}
        except json.JSONDecodeError:
            content = {"raw": report.content}

        return {
            "id": report.id,
            "start_date": report.start_date.strftime("%Y-%m-%d"),
            "end_date": report.end_date.strftime("%Y-%m-%d"),
            "created_at": report.created_at.strftime("%Y-%m-%d %H:%M"),
            "content": content,
        }

    def _collect_weekly_stats(self, start_date: datetime, end_date: datetime) -> dict:
        """收集本周统计数据"""
        # 本周采集/阅读的文章
        articles_count = (
            self.db.query(Article)
            .filter(Article.collected_at >= start_date, Article.collected_at <= end_date)
            .count()
        )

        # 本周分析的文章
        analyzed_count = (
            self.db.query(Analysis)
            .filter(Analysis.created_at >= start_date, Analysis.created_at <= end_date)
            .count()
        )

        # 本周反馈数
        feedback_count = (
            self.db.query(AnalysisFeedback)
            .filter(
                AnalysisFeedback.created_at >= start_date,
                AnalysisFeedback.created_at <= end_date,
            )
            .count()
        )

        accurate_count = (
            self.db.query(AnalysisFeedback)
            .filter(
                AnalysisFeedback.created_at >= start_date,
                AnalysisFeedback.created_at <= end_date,
                AnalysisFeedback.rating == "accurate",
            )
            .count()
        )

        # 本周新增技能
        new_skills = (
            self.db.query(UserSkill)
            .filter(
                UserSkill.updated_at >= start_date,
                UserSkill.updated_at <= end_date,
            )
            .all()
        )

        # 本周绩效素材
        new_achievements = (
            self.db.query(Achievement)
            .filter(
                Achievement.created_at >= start_date,
                Achievement.created_at <= end_date,
            )
            .all()
        )

        # 本周收藏
        new_bookmarks = (
            self.db.query(Bookmark)
            .filter(
                Bookmark.created_at >= start_date,
                Bookmark.created_at <= end_date,
            )
            .count()
        )

        # 本周高价值文章（relevance_score > 0.7）
        top_articles = (
            self.db.query(Article, Analysis)
            .join(Analysis, Article.id == Analysis.article_id)
            .filter(
                Article.collected_at >= start_date,
                Article.collected_at <= end_date,
                Analysis.relevance_score > 0.7,
            )
            .order_by(Analysis.relevance_score.desc())
            .limit(5)
            .all()
        )

        return {
            "articles_count": articles_count,
            "analyzed_count": analyzed_count,
            "feedback_count": feedback_count,
            "accurate_count": accurate_count,
            "new_skills": [{"name": s.name, "category": s.category} for s in new_skills],
            "new_achievements": [a.title for a in new_achievements],
            "new_bookmarks": new_bookmarks,
            "top_articles": [
                {"title": a.title, "url": a.url, "score": an.relevance_score}
                for a, an in top_articles
            ],
        }

    async def _generate_content_with_llm(
        self, stats: dict, start_date: datetime, end_date: datetime,
    ) -> dict:
        """使用LLM生成周报内容"""
        prompt = (
            f"以下是我 {start_date.strftime('%Y-%m-%d')} 至 "
            f"{end_date.strftime('%Y-%m-%d')} 这一周的技术情报活动统计：\n\n"
            f"- 采集文章数：{stats['articles_count']}\n"
            f"- 分析文章数：{stats['analyzed_count']}\n"
            f"- 反馈次数：{stats['feedback_count']}（其中{stats['accurate_count']}条标记为准确）\n"
            f"- 新增收藏：{stats['new_bookmarks']}\n"
            f"- 新增/更新技能：{json.dumps(stats['new_skills'], ensure_ascii=False)}\n"
            f"- 新增绩效素材：{json.dumps(stats['new_achievements'], ensure_ascii=False)}\n"
            f"- 本周高价值文章：{json.dumps(stats['top_articles'], ensure_ascii=False)}\n\n"
            "请生成一份简洁的周报，包含：\n"
            "1. 本周技术关注重点（3-5个要点）\n"
            "2. 重要发现摘要\n"
            "3. 技能成长记录\n"
            "4. 下周关注建议\n"
            "用中文输出，保持简洁。"
        )

        system_prompt = "你是一位技术团队的周报助手，帮我将技术情报活动整理成简洁的周报。"

        try:
            response = await self.llm.call_llm(prompt, system_prompt)
            return {
                "llm_summary": response,
                "stats": stats,
            }
        except Exception as e:
            logger.error(f"[周报] LLM生成失败: {e}")
            return {
                "llm_summary": "（LLM生成失败）",
                "stats": stats,
            }
