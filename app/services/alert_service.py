"""
高价值信息实时告警
分析完成后检查是否命中高价值规则，命中则立即发送告警邮件
"""
from datetime import datetime, timedelta
from sqlalchemy.orm import Session

from app.models import Analysis, Article, AnalysisFeedback
from app.config import settings


class AlertService:
    """实时告警服务"""

    def __init__(self, db: Session):
        self.db = db
        self.cooldown_hours = settings.ALERT_COOLDOWN_HOURS

    async def check_and_alert(self, analysis: Analysis):
        """检查分析结果是否需要告警"""
        if not settings.ALERT_ENABLED:
            return

        # 判断是否高价值
        is_high_value = False
        reasons = []

        # 规则1：成熟度=生产可用 且 预期收益含"高"
        if analysis.maturity_level == "生产可用" and analysis.expected_benefit:
            if "高" in analysis.expected_benefit or ">15%" in analysis.expected_benefit:
                is_high_value = True
                reasons.append("生产可用+高收益")

        # 规则2：相关性评分 > 0.9
        if analysis.relevance_score >= 0.9:
            is_high_value = True
            reasons.append(f"高相关性评分({analysis.relevance_score:.1f})")

        if not is_high_value:
            return

        # 检查冷却时间（同一痛点24小时内最多告警1次）
        import json
        pain_point_ids = json.loads(analysis.matched_pain_points) if analysis.matched_pain_points else []
        if self._is_in_cooldown(pain_point_ids):
            return

        # 发送告警邮件
        article = self.db.query(Article).filter(Article.id == analysis.article_id).first()
        if article:
            content = self._build_alert_content(article, analysis, reasons)
            from app.services.email_sender import EmailSender
            sender = EmailSender()
            await sender.send_alert(
                subject=f"高价值技术发现: {article.title[:50]}",
                content=content,
            )

    def _is_in_cooldown(self, pain_point_ids: list) -> bool:
        """检查是否在冷却期内"""
        cutoff = datetime.now() - timedelta(hours=self.cooldown_hours)
        recent = (
            self.db.query(Analysis)
            .filter(Analysis.created_at >= cutoff)
            .all()
        )

        import json
        alerted_pain_points = set()
        for a in recent:
            if a.matched_pain_points:
                pps = json.loads(a.matched_pain_points)
                alerted_pain_points.update(pps)

        # 如果所有痛点都在冷却期内，则跳过
        return all(pp in alerted_pain_points for pp in pain_point_ids) if pain_point_ids else False

    def _build_alert_content(self, article: Article, analysis: Analysis, reasons: list) -> str:
        """构建告警内容"""
        import json
        return f"""
发现高价值技术情报！

标题: {article.title}
来源: {article.source}
链接: {article.url}

告警原因: {', '.join(reasons)}

核心方案: {analysis.core_solution}
成熟度: {analysis.maturity_level}
接入成本: {analysis.integration_effort}
预期收益: {analysis.expected_benefit}
风险: {json.loads(analysis.key_risks) if analysis.key_risks else '无'}
下一步: {analysis.next_step}
"""
