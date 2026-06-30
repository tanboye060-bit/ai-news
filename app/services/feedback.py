"""
分析反馈收集与Prompt优化
反馈数据用于持续优化分析Prompt质量（Few-shot注入）
"""
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import AnalysisFeedback, Analysis


class FeedbackService:
    """分析反馈服务"""

    def __init__(self, db: Session):
        self.db = db

    def submit_feedback(self, analysis_id: int, rating: str, comment: str = ""):
        """提交分析反馈"""
        fb = AnalysisFeedback(
            analysis_id=analysis_id,
            rating=rating,
            comment=comment,
            created_at=datetime.now(),
        )
        self.db.add(fb)
        self.db.commit()

    def get_feedback_stats(self) -> dict:
        """获取反馈统计"""
        total = self.db.query(func.count(AnalysisFeedback.id)).scalar() or 0
        by_rating = (
            self.db.query(AnalysisFeedback.rating, func.count(AnalysisFeedback.id))
            .group_by(AnalysisFeedback.rating)
            .all()
        )
        return {
            "total": total,
            "by_rating": {r: c for r, c in by_rating},
            "accuracy_rate": (
                (by_rating[0][1] / total * 100) if total > 0 and by_rating else 0
            ),
        }

    def get_few_shot_examples(self, max_examples: int = 3) -> str:
        """获取历史反馈中的Few-shot示例（用于优化Prompt）"""
        # 获取"准确"的案例
        accurate = (
            self.db.query(Analysis)
            .join(AnalysisFeedback)
            .filter(AnalysisFeedback.rating == "accurate")
            .order_by(AnalysisFeedback.created_at.desc())
            .limit(max_examples)
            .all()
        )

        # 获取"不准确"的案例
        inaccurate = (
            self.db.query(Analysis)
            .join(AnalysisFeedback)
            .filter(AnalysisFeedback.rating == "inaccurate")
            .order_by(AnalysisFeedback.created_at.desc())
            .limit(max_examples)
            .all()
        )

        examples = []
        for a in accurate:
            if a.raw_llm_response:
                examples.append(f"好的分析示例：\n{a.raw_llm_response}")

        for a in inaccurate:
            if a.raw_llm_response:
                fb = self.db.query(AnalysisFeedback).filter(
                    AnalysisFeedback.analysis_id == a.id
                ).first()
                comment = fb.comment if fb else ""
                examples.append(f"不准确的分析示例（问题：{comment}）：\n{a.raw_llm_response}")

        return "\n\n".join(examples) if examples else ""
