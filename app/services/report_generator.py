"""
周期报告生成器
支持月度/季度/半年度/年度报告
"""
import json
from datetime import datetime, timedelta
from sqlalchemy.orm import Session

from app.models import PeriodicReport, Analysis, Article


class ReportGenerator:
    """周期报告生成器"""

    def __init__(self, db: Session):
        self.db = db

    async def generate_report(self, period_type: str = "monthly") -> PeriodicReport:
        """生成指定类型的周期报告"""
        start_date, end_date = self._get_period_range(period_type)

        # 查询周期内的高价值分析
        analyses = (
            self.db.query(Analysis)
            .filter(Analysis.created_at >= start_date, Analysis.created_at <= end_date)
            .order_by(Analysis.relevance_score.desc())
            .all()
        )

        # 构建报告数据
        report_data = self._build_report_data(analyses, period_type, start_date, end_date)

        # 调用LLM生成报告
        from app.services.llm_client import LLMClient
        llm = LLMClient(self.db)

        prompt = f"""请基于以下{period_type}技术情报数据，生成一份结构化的周期报告（中文）：

统计周期：{start_date.strftime('%Y-%m-%d')} 至 {end_date.strftime('%Y-%m-%d')}
总分析数：{len(analyses)}

Top 10 重要技术突破：
{json.dumps(report_data['top_items'][:10], ensure_ascii=False, indent=2)}

痛点分布：{json.dumps(report_data['pain_point_dist'], ensure_ascii=False)}

请输出以下格式的报告：
1. 领域趋势概述
2. Top 10 重要技术突破（每项含：标题、核心方案、成熟度、来源链接）
3. 各痛点领域的解决进展
4. 下阶段关注重点与建议
"""
        content = await llm.call_llm(prompt, purpose="report")

        # 保存报告
        report = PeriodicReport(
            period_type=period_type,
            start_date=start_date,
            end_date=end_date,
            content=content,
            top_articles=json.dumps([a.article_id for a in analyses[:10]]),
            created_at=datetime.now(),
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def _get_period_range(self, period_type: str) -> tuple:
        """计算周期范围"""
        now = datetime.now()
        if period_type == "monthly":
            start = (now.replace(day=1) - timedelta(days=1)).replace(day=1)
            end = now.replace(day=1) - timedelta(seconds=1)
        elif period_type == "quarterly":
            quarter_month = ((now.month - 1) // 3) * 3 + 1
            start = now.replace(month=quarter_month, day=1) - timedelta(days=90)
            end = now.replace(month=quarter_month, day=1) - timedelta(seconds=1)
        elif period_type == "semi_annual":
            if now.month <= 6:
                start = now.replace(month=1, day=1, year=now.year-1)
                end = now.replace(month=7, day=1, year=now.year-1) - timedelta(seconds=1)
            else:
                start = now.replace(month=1, day=1)
                end = now.replace(month=7, day=1) - timedelta(seconds=1)
        elif period_type == "annual":
            start = now.replace(month=1, day=1, year=now.year-1)
            end = now.replace(month=1, day=1) - timedelta(seconds=1)
        else:
            start = now - timedelta(days=30)
            end = now
        return start, end

    def _build_report_data(self, analyses: list, period_type: str, start: datetime, end: datetime) -> dict:
        """构建报告数据"""
        top_items = []
        pain_point_dist = {}

        for a in analyses[:20]:
            article = self.db.query(Article).filter(Article.id == a.article_id).first()
            top_items.append({
                "title": article.title if article else "",
                "url": article.url if article else "",
                "core_solution": a.core_solution,
                "maturity": a.maturity_level,
                "score": a.relevance_score,
            })

            if a.matched_pain_points:
                pps = json.loads(a.matched_pain_points)
                for pp in pps:
                    pain_point_dist[pp] = pain_point_dist.get(pp, 0) + 1

        return {"top_items": top_items, "pain_point_dist": pain_point_dist}
