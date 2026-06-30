"""
薪资区间分析
基于用户技能画像与JD数据匹配，LLM分析市场稀缺性
"""
import json
import logging
import re
from typing import Optional

from sqlalchemy.orm import Session

from app.models import UserSkill, JobDescription
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)


class SalaryAnalyzer:
    """薪资分析服务"""

    def __init__(self, db: Session):
        self.db = db
        self.llm = LLMClient(db)

    def estimate_salary(self, user_skills: Optional[list] = None) -> dict:
        """
        薪资估算：将用户技能画像与JD数据进行匹配
        输出保守区间（P25-P50）+ 乐观区间（P50-P75）
        """
        # 获取用户技能
        if user_skills is None:
            skills = self.db.query(UserSkill).all()
            user_skills = [
                {"name": s.name, "proficiency": s.proficiency, "category": s.category}
                for s in skills
            ]

        if not user_skills:
            return {
                "conservative_range": "数据不足",
                "optimistic_range": "数据不足",
                "market_analysis": "请先维护技能画像",
                "matched_jd_count": 0,
            }

        # 获取所有JD
        jds = self.db.query(JobDescription).all()
        if not jds:
            return {
                "conservative_range": "数据不足",
                "optimistic_range": "数据不足",
                "market_analysis": "暂无招聘数据，请先采集JD",
                "matched_jd_count": 0,
            }

        # 技能匹配统计
        matched_jds = []
        skill_names = {s["name"].lower() for s in user_skills}

        for jd in jds:
            try:
                jd_skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                jd_skills = []

            jd_skill_lower = {s.lower() for s in jd_skills}
            overlap = skill_names & jd_skill_lower
            if overlap:
                matched_jds.append({
                    "title": jd.title,
                    "company": jd.company,
                    "salary": jd.salary_range,
                    "overlap_skills": list(overlap),
                    "overlap_ratio": len(overlap) / max(len(jd_skill_lower), 1),
                })

        # 按匹配度排序
        matched_jds.sort(key=lambda x: x["overlap_ratio"], reverse=True)

        # 统计匹配JD的薪资
        salaries = []
        for jd in matched_jds:
            avg = self._parse_salary_avg(jd["salary"])
            if avg is not None:
                salaries.append(avg)

        if not salaries:
            return {
                "conservative_range": "无法估算（匹配的JD无薪资信息）",
                "optimistic_range": "无法估算",
                "market_analysis": f"匹配到 {len(matched_jds)} 个相关岗位，但缺少薪资数据",
                "matched_jd_count": len(matched_jds),
            }

        salaries.sort()
        n = len(salaries)
        p25 = salaries[max(0, n // 4)]
        p50 = salaries[n // 2]
        p75 = salaries[min(n - 1, 3 * n // 4)]

        # 计算用户技能稀缺性
        skill_rarity = self._analyze_skill_rarity(user_skills, jds)

        return {
            "conservative_range": f"{p25:.0f}k-{p50:.0f}k",
            "optimistic_range": f"{p50:.0f}k-{p75:.0f}k",
            "median": f"{p50:.0f}k",
            "matched_jd_count": len(matched_jds),
            "skill_rarity": skill_rarity,
            "top_matched_positions": matched_jds[:5],
        }

    def analyze_skill_gap(
        self, user_skills: Optional[list] = None,
        target_position: str = "AI工程师",
    ) -> dict:
        """
        对比用户技能与目标岗位JD的技能差距
        输出缺失技能列表、市场需求量、学习优先级
        """
        if user_skills is None:
            skills = self.db.query(UserSkill).all()
            user_skills = [s.name.lower() for s in skills]
        else:
            user_skills = [s.lower() for s in user_skills]

        # 搜索匹配目标岗位的JD
        jds = (
            self.db.query(JobDescription)
            .filter(JobDescription.title.contains(target_position))
            .all()
        )
        if not jds:
            # 放宽搜索
            jds = self.db.query(JobDescription).all()

        # 统计目标岗位的技能需求
        required_skills: dict[str, int] = {}
        for jd in jds:
            try:
                skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                skills = []
            for s in skills:
                s = s.strip()
                if s:
                    required_skills[s] = required_skills.get(s, 0) + 1

        # 找出缺失技能
        user_skill_set = set(user_skills)
        missing = []
        for skill, count in sorted(required_skills.items(), key=lambda x: x[1], reverse=True):
            if skill.lower() not in user_skill_set:
                missing.append({
                    "skill": skill,
                    "demand_count": count,
                    "demand_ratio": round(count / max(len(jds), 1), 3),
                    "priority": "高" if count >= len(jds) * 0.3 else ("中" if count >= len(jds) * 0.1 else "低"),
                })

        return {
            "target_position": target_position,
            "total_jds_analyzed": len(jds),
            "missing_skills": missing[:15],  # Top 15
            "already_have": list(user_skill_set & {s.lower() for s in required_skills}),
        }

    def _parse_salary_avg(self, salary_range: str) -> Optional[float]:
        """解析薪资范围返回平均值（k）"""
        if not salary_range:
            return None
        match = re.search(r'(\d+)[kK]?\s*[-~至]\s*(\d+)[kK]?', salary_range)
        if match:
            return (float(match.group(1)) + float(match.group(2))) / 2
        return None

    def _analyze_skill_rarity(self, user_skills: list, jds: list) -> list[dict]:
        """分析用户技能在市场中的稀缺性"""
        # 统计每个技能在JD中出现的次数
        skill_freq: dict[str, int] = {}
        for jd in jds:
            try:
                jd_skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                jd_skills = []
            for s in jd_skills:
                s = s.strip().lower()
                if s:
                    skill_freq[s] = skill_freq.get(s, 0) + 1

        total_jds = max(len(jds), 1)
        rarity = []
        for skill in user_skills:
            name = skill["name"].lower()
            count = skill_freq.get(name, 0)
            ratio = count / total_jds

            if ratio > 0.5:
                scarcity = "常见"
            elif ratio > 0.2:
                scarcity = "中等需求"
            elif ratio > 0.05:
                scarcity = "较稀缺"
            else:
                scarcity = "非常稀缺（高溢价）" if count > 0 else "市场无数据"

            rarity.append({
                "skill": skill["name"],
                "market_count": count,
                "market_ratio": round(ratio, 3),
                "scarcity": scarcity,
            })

        return sorted(rarity, key=lambda x: x["market_ratio"])
