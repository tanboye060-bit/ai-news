"""
学习路径推荐（ROI模型）
ROI = (薪资涨幅贡献 × 市场需求度 × 与已有技术交集系数) / 预估学习时间
"""
import json
import logging
import re
from typing import Optional

from sqlalchemy.orm import Session

from app.models import UserSkill, JobDescription, TechRelation

logger = logging.getLogger(__name__)

# 技术复杂度估算（天，默认值，可根据实际调整）
TECH_LEARNING_DAYS = {
    "python": 10, "pytorch": 30, "tensorflow": 25, "langchain": 15,
    "llama-index": 15, "rag": 20, "vector database": 15, "fastapi": 10,
    "docker": 7, "kubernetes": 20, "cuda": 30, "vllm": 15, "tensorrt": 20,
    "transformers": 25, "lora": 15, "rlhf": 20, "dpo": 15,
    "elasticsearch": 15, "redis": 7, "postgresql": 10, "neo4j": 15,
    "agent": 20, "tool calling": 10, "mcp": 10, "function calling": 10,
    "stable diffusion": 20, "comfyui": 10, "multimodal": 25,
    "knowledge graph": 20, "fine-tuning": 20, "quantization": 15,
    "kv cache": 15, "prompt engineering": 7, "evaluation": 15,
    "langfuse": 7, "phoenix": 7, "wandb": 7, "mlflow": 10,
    # 热门技术
    "deepseek": 10, "deepseek-r1": 10, "deepseek-v3": 10,
    "ollama": 7, "llm部署": 15,
    "openclaw": 25, "具身智能": 30, "机器人": 30,
    "dify": 10, "coze": 10, "低代码平台": 10,
    "cursor": 5, "copilot": 5, "ai编程": 7,
    "openai assistants": 10, "threads api": 10,
    "llamaindex": 15,
    # AI领域外技术
    "golang": 20, "rust": 30, "react": 15, "vue": 15,
    "aws": 15, "kafka": 15, "spark": 20, "flink": 20,
}

# 技能组合加分表（同时掌握这些技术组合会获得额外ROI加成）
TECH_COMBOS = {
    "RAG全栈": {"techs": {"rag", "vector database", "embedding", "llamaindex"}, "bonus": 1.5},
    "Agent开发": {"techs": {"agent", "tool calling", "function calling", "langchain"}, "bonus": 1.4},
    "LLM工程化": {"techs": {"lora", "fine-tuning", "quantization", "vllm"}, "bonus": 1.5},
    "AI全栈应用": {"techs": {"python", "fastapi", "docker", "rag"}, "bonus": 1.3},
    "多模态开发": {"techs": {"multimodal", "stable diffusion", "comfyui"}, "bonus": 1.3},
}


class LearningPathRecommender:
    """学习路径推荐服务"""

    def __init__(self, db: Session):
        self.db = db

    def calculate_roi(self, technology: str) -> dict:
        """
        计算单项技术的学习ROI（升级版）
        ROI = (salary^1.3 × demand × synergy^1.5 × combo_bonus) / time_cost
        - 薪资影响大的技术权重更高（非线性放大）
        - 与已有技术交集多的技术权重更高
        - 复杂技术(>15天)有额外时间惩罚
        """
        tech_lower = technology.lower()

        # 1. 薪资涨幅贡献
        salary_contribution = self._estimate_salary_contribution(tech_lower)

        # 2. 市场需求度
        market_demand = self._get_market_demand(tech_lower)

        # 3. 与已有技术交集系数
        synergy = self._calculate_synergy(tech_lower)

        # 4. 预估学习时间（天）
        learning_days = TECH_LEARNING_DAYS.get(tech_lower, 15)

        # 调整学习时间：相关已掌握技术减少时间
        user_skills = self.db.query(UserSkill).all()
        user_skill_names = {s.name.lower() for s in user_skills}
        related_techs = self._get_related_techs(tech_lower)
        overlap = related_techs & user_skill_names
        if overlap:
            learning_days = max(5, int(learning_days * (1 - 0.15 * len(overlap))))

        # 5. 技能组合加分
        combo_bonus = self._calculate_combo_bonus(tech_lower, user_skill_names)

        # ROI 计算（升级版：非线性权重）
        salary_weight = max(salary_contribution, 1.0) ** 1.3
        synergy_weight = max(synergy, 0.5) ** 1.5
        time_cost = learning_days * (1 + 0.1 * max(0, learning_days - 15))  # 复杂技术额外惩罚

        roi = (salary_weight * max(market_demand, 0.05) * synergy_weight * combo_bonus) / max(time_cost, 1)

        return {
            "technology": technology,
            "roi": round(roi, 4),
            "salary_contribution": round(salary_contribution, 2),
            "market_demand": round(market_demand, 3),
            "synergy_coefficient": round(synergy, 2),
            "combo_bonus": round(combo_bonus, 2),
            "estimated_days": learning_days,
        }

    def recommend_learning_path(self, top_n: int = 10) -> list[dict]:
        """
        对AI领域内+领域外技术统一计算ROI，按降序返回Top N推荐
        """
        from app.career.skill_assessment import CORE_TECHNOLOGIES

        # 构建技术 tier 映射
        tech_tier_map = {t["name"]: t.get("tier", 2) for t in CORE_TECHNOLOGIES}

        # 收集所有候选技术
        candidate_techs = self._get_all_candidate_techs()

        # 排除用户已掌握的技术（熟练度>=4）
        user_skills = self.db.query(UserSkill).all()
        mastered = {s.name.lower() for s in user_skills if s.proficiency >= 4}

        results = []
        for tech in candidate_techs:
            if tech.lower() in mastered:
                continue
            roi_data = self.calculate_roi(tech)
            # 添加tier信息
            roi_data["tier"] = tech_tier_map.get(tech, None)
            results.append(roi_data)

        # 按ROI降序排列
        results.sort(key=lambda x: x["roi"], reverse=True)

        # 添加推荐理由
        for i, r in enumerate(results[:top_n]):
            r["rank"] = i + 1
            r["reason"] = self._generate_reason(r)

        return results[:top_n]

    def get_market_trend(self, technology: str) -> dict:
        """展示该技术在JD中的需求趋势"""
        tech_lower = technology.lower()
        jds = self.db.query(JobDescription).all()

        # 按月统计出现次数
        monthly: dict[str, int] = {}
        for jd in jds:
            try:
                skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                skills = []

            if tech_lower in {s.lower() for s in skills}:
                month_key = jd.collected_at.strftime("%Y-%m") if jd.collected_at else "unknown"
                monthly[month_key] = monthly.get(month_key, 0) + 1

        return {
            "technology": technology,
            "monthly_demand": dict(sorted(monthly.items())),
            "total_mentions": sum(monthly.values()),
        }

    # ── 内部方法 ──────────────────────────────

    def _estimate_salary_contribution(self, tech_lower: str) -> float:
        """估算掌握该技术后的薪资涨幅（k/月）"""
        jds = self.db.query(JobDescription).all()
        if not jds:
            return 5.0  # 默认值

        with_tech = []
        without_tech = []

        for jd in jds:
            try:
                skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                skills = []

            avg_salary = self._parse_salary_avg(jd.salary_range)
            if avg_salary is None:
                continue

            if tech_lower in {s.lower() for s in skills}:
                with_tech.append(avg_salary)
            else:
                without_tech.append(avg_salary)

        if with_tech and without_tech:
            avg_with = sum(with_tech) / len(with_tech)
            avg_without = sum(without_tech) / len(without_tech)
            return max(1.0, avg_with - avg_without)
        elif with_tech:
            return sum(with_tech) / len(with_tech) * 0.2  # 估算20%涨幅
        return 3.0  # 默认

    def _get_market_demand(self, tech_lower: str) -> float:
        """获取市场需求度（0-1）"""
        jds = self.db.query(JobDescription).all()
        if not jds:
            return 0.1

        count = 0
        for jd in jds:
            try:
                skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                skills = []
            if tech_lower in {s.lower() for s in skills}:
                count += 1

        return count / len(jds)

    def _calculate_synergy(self, tech_lower: str) -> float:
        """计算与已有技术的协同系数（0.5-2.0）"""
        user_skills = self.db.query(UserSkill).all()
        if not user_skills:
            return 1.0

        related = self._get_related_techs(tech_lower)
        user_skill_names = {s.name.lower() for s in user_skills}
        overlap = related & user_skill_names

        if not overlap:
            return 0.8  # 无协同

        # 每个相关已掌握技术+0.3，上限2.0
        synergy = 1.0 + 0.3 * len(overlap)
        return min(2.0, synergy)

    def _calculate_combo_bonus(self, tech_lower: str, user_skill_names: set) -> float:
        """计算技能组合加分：如果用户已掌握某组合中的其他技术，获得额外加成"""
        bonus = 1.0
        for combo_name, combo in TECH_COMBOS.items():
            combo_techs = combo["techs"]
            if tech_lower in combo_techs:
                # 检查用户已掌握该组合中的其他技术
                other_techs = combo_techs - {tech_lower}
                mastered_in_combo = other_techs & user_skill_names
                if len(mastered_in_combo) >= len(other_techs) * 0.5:
                    bonus = max(bonus, combo["bonus"])
        return bonus

    def _get_related_techs(self, tech_lower: str) -> set:
        """从TechRelation表获取关联技术"""
        relations = (
            self.db.query(TechRelation)
            .filter(
                (TechRelation.tech_a == tech_lower) |
                (TechRelation.tech_b == tech_lower)
            )
            .all()
        )
        related = set()
        for r in relations:
            if r.tech_a.lower() == tech_lower:
                related.add(r.tech_b.lower())
            else:
                related.add(r.tech_a.lower())
        return related

    def _get_all_candidate_techs(self) -> list[str]:
        """收集所有候选技术（JD中出现过的 + 预定义列表）"""
        techs = set(TECH_LEARNING_DAYS.keys())

        # 从JD中提取
        jds = self.db.query(JobDescription).all()
        for jd in jds:
            try:
                skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                skills = []
            for s in skills:
                techs.add(s.strip().lower())

        return list(techs)

    def _parse_salary_avg(self, salary_range: str) -> Optional[float]:
        if not salary_range:
            return None
        match = re.search(r'(\d+)[kK]?\s*[-~至]\s*(\d+)[kK]?', salary_range)
        if match:
            return (float(match.group(1)) + float(match.group(2))) / 2
        return None

    def _generate_reason(self, roi_data: dict) -> str:
        """生成推荐理由"""
        parts = []
        if roi_data["market_demand"] > 0.3:
            parts.append("市场需求高")
        elif roi_data["market_demand"] > 0.1:
            parts.append("市场需求中等")

        if roi_data["synergy_coefficient"] > 1.3:
            parts.append("与现有技能强协同")
        elif roi_data["synergy_coefficient"] > 1.0:
            parts.append("与现有技能有协同")

        if roi_data.get("combo_bonus", 1.0) > 1.0:
            parts.append(f"技能组合加成{roi_data['combo_bonus']}x")

        if roi_data["salary_contribution"] > 10:
            parts.append("薪资涨幅显著")
        elif roi_data["salary_contribution"] > 5:
            parts.append("薪资有提升空间")

        if roi_data["estimated_days"] <= 10:
            parts.append("学习成本低")

        return "；".join(parts) if parts else "综合ROI较优"

    def get_tier_salary_range(self, tech_names: list[str]) -> dict:
        """
        根据指定层级的技术列表，计算掌握这些技术后的薪资区间
        返回: {conservative, median, optimistic}
        """
        jds = self.db.query(JobDescription).all()
        if not jds:
            return {"conservative": "N/A", "median": "N/A", "optimistic": "N/A"}

        tech_lower = {t.lower() for t in tech_names}
        matched_salaries = []

        for jd in jds:
            try:
                jd_skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                jd_skills = []
            jd_skills_lower = {s.strip().lower() for s in jd_skills}

            # 该JD需要的技能与当前层级技术有交集
            overlap = tech_lower & jd_skills_lower
            if overlap:
                salary = self._parse_salary_avg(jd.salary_range)
                if salary:
                    matched_salaries.append(salary)

        if not matched_salaries:
            return {"conservative": "N/A", "median": "N/A", "optimistic": "N/A"}

        matched_salaries.sort()
        n = len(matched_salaries)
        return {
            "conservative": f"{round(matched_salaries[0] * 0.9, 1)}k",
            "median": f"{round(matched_salaries[n // 2], 1)}k",
            "optimistic": f"{round(matched_salaries[-1] * 1.1, 1)}k",
        }
