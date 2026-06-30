"""
个人技能画像管理
自动推断（基于用户行为）+ 手动维护技能画像
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models import (
    UserSkill, AnalysisFeedback, Analysis, Article,
    Bookmark, Achievement,
)

logger = logging.getLogger(__name__)


class SkillProfileService:
    """技能画像服务"""

    def __init__(self, db: Session):
        self.db = db

    def auto_infer_skills(self) -> int:
        """
        根据用户行为自动推断技能点：
        - 用户标记"准确"的分析 → 关联技术加入技能库（熟练度+1）
        - 用户收藏的文章 → 关联技术熟练度微调
        - 用户验证过的技术方案 → 标记为"已验证"
        """
        new_count = 0

        # 1. 从"准确"反馈推断技能
        accurate_feedbacks = (
            self.db.query(AnalysisFeedback)
            .filter(AnalysisFeedback.rating == "accurate")
            .all()
        )

        for fb in accurate_feedbacks:
            analysis = self.db.query(Analysis).filter(Analysis.id == fb.analysis_id).first()
            if not analysis or not analysis.matched_pain_points:
                continue

            try:
                pain_points = json.loads(analysis.matched_pain_points)
            except (json.JSONDecodeError, TypeError):
                pain_points = []

            for pp in pain_points:
                skill = self._get_or_create_skill(pp, category=pp)
                if skill.source_type == "auto":
                    skill.proficiency = min(5, skill.proficiency + 1)
                    skill.is_verified = True
                    # 关联文章
                    self._append_article_id(skill, analysis.article_id)
                new_count += 1

        # 2. 从收藏推断兴趣技能
        bookmarks = self.db.query(Bookmark).all()
        for bm in bookmarks:
            analysis = (
                self.db.query(Analysis)
                .filter(Analysis.article_id == bm.article_id)
                .first()
            )
            if not analysis or not analysis.matched_pain_points:
                continue
            try:
                pain_points = json.loads(analysis.matched_pain_points)
            except (json.JSONDecodeError, TypeError):
                continue

            for pp in pain_points:
                skill = self._get_or_create_skill(pp, category=pp)
                if skill.proficiency < 2 and skill.source_type == "auto":
                    skill.proficiency = 2  # 收藏代表一定关注度
                self._append_article_id(skill, bm.article_id)

        self.db.commit()
        return new_count

    def manual_update_skill(
        self, name: str, proficiency: int = 1,
        category: Optional[str] = None,
    ) -> UserSkill:
        """手动新增或修改技能"""
        skill = self.db.query(UserSkill).filter(UserSkill.name == name).first()
        if skill:
            skill.proficiency = proficiency
            if category:
                skill.category = category
            skill.source_type = "manual"
        else:
            skill = UserSkill(
                name=name,
                category=category or "",
                proficiency=proficiency,
                source_type="manual",
            )
            self.db.add(skill)
        self.db.commit()
        self.db.refresh(skill)
        return skill

    def get_skill_radar(self) -> dict:
        """返回技能雷达图数据（按领域分组）"""
        skills = self.db.query(UserSkill).order_by(UserSkill.category).all()

        categories: dict[str, list] = {}
        for s in skills:
            cat = s.category or "其他"
            categories.setdefault(cat, []).append({
                "name": s.name,
                "proficiency": s.proficiency,
                "is_verified": s.is_verified,
            })

        # 雷达图数据：每个类别取平均熟练度
        radar_labels = list(categories.keys())
        radar_values = [
            round(sum(s["proficiency"] for s in items) / len(items), 1)
            for items in categories.values()
        ]

        return {
            "labels": radar_labels,
            "values": radar_values,
            "details": categories,
        }

    def detect_skill_decay(self) -> list[dict]:
        """超过6个月未更新的技术标记为'可能过时'"""
        threshold = datetime.now() - timedelta(days=180)
        stale_skills = (
            self.db.query(UserSkill)
            .filter(UserSkill.updated_at < threshold)
            .all()
        )
        return [
            {
                "name": s.name,
                "category": s.category,
                "proficiency": s.proficiency,
                "last_updated": s.updated_at.isoformat() if s.updated_at else None,
            }
            for s in stale_skills
        ]

    # ── 内部工具方法 ───────────────────────────

    def _get_or_create_skill(self, name: str, category: str = "") -> UserSkill:
        skill = self.db.query(UserSkill).filter(UserSkill.name == name).first()
        if not skill:
            skill = UserSkill(
                name=name,
                category=category,
                proficiency=1,
                source_type="auto",
            )
            self.db.add(skill)
            self.db.flush()
        return skill

    def _append_article_id(self, skill: UserSkill, article_id: int):
        try:
            ids = json.loads(skill.related_article_ids) if skill.related_article_ids else []
        except (json.JSONDecodeError, TypeError):
            ids = []
        if article_id not in ids:
            ids.append(article_id)
            skill.related_article_ids = json.dumps(ids)
