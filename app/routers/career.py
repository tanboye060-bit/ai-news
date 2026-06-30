"""能力评估/薪资/学习路径/技术图谱API"""
import re
import json
import logging
from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from app.database import get_db, templates

logger = logging.getLogger(__name__)

router = APIRouter()


class AssessmentAnswer(BaseModel):
    id: int
    selected: str


class AssessmentSubmit(BaseModel):
    answers: list[AssessmentAnswer]
    questions: list[dict] = []


class SkillInput(BaseModel):
    name: str
    proficiency: int = 3
    category: Optional[str] = None


@router.get("/")
async def career_dashboard(request: Request, db: Session = Depends(get_db)):
    """职业发展主页（技能画像+薪资+学习路径）"""
    from app.models import UserSkill, JobDescription
    from app.career.skill_profile import SkillProfileService

    skills = db.query(UserSkill).order_by(UserSkill.proficiency.desc()).all()
    recent_jds = db.query(JobDescription).order_by(JobDescription.collected_at.desc()).limit(10).all()

    # 技能雷达图数据
    svc = SkillProfileService(db)
    radar = svc.get_skill_radar()

    # 序列化技能列表为字典（前端Alpine.js需要JSON）
    skills_data = [
        {
            "id": s.id,
            "name": s.name,
            "category": s.category or "",
            "proficiency": s.proficiency,
            "is_verified": s.is_verified,
        }
        for s in skills
    ]

    return templates.TemplateResponse(
        request,
        "career.html",
        {
            "skills": skills_data,
            "recent_jds": recent_jds,
            "skill_labels": radar["labels"],
            "skill_values": radar["values"],
        },
    )


@router.get("/salary-manage")
async def salary_manage_page(request: Request):
    """薪资数据管理页面"""
    return templates.TemplateResponse(request, "salary_manage.html")


@router.get("/skills")
async def get_skills(db: Session = Depends(get_db)):
    """获取技能画像数据（JSON，用于雷达图）"""
    from app.career.skill_profile import SkillProfileService
    svc = SkillProfileService(db)
    return svc.get_skill_radar()


@router.post("/skills")
async def update_skill(data: dict, db: Session = Depends(get_db)):
    """手动更新技能"""
    from app.career.skill_profile import SkillProfileService
    svc = SkillProfileService(db)
    skill = svc.manual_update_skill(
        name=data.get("name", ""),
        proficiency=data.get("proficiency", 1),
        category=data.get("category"),
    )
    return {"ok": True, "skill_id": skill.id}


@router.post("/skills/auto-infer")
async def auto_infer_skills(db: Session = Depends(get_db)):
    """自动推断技能"""
    from app.career.skill_profile import SkillProfileService
    svc = SkillProfileService(db)
    count = svc.auto_infer_skills()
    return {"ok": True, "new_count": count}


@router.get("/salary")
async def salary_estimate(db: Session = Depends(get_db)):
    """薪资估算"""
    from app.career.salary_analyzer import SalaryAnalyzer
    analyzer = SalaryAnalyzer(db)
    return analyzer.estimate_salary()


@router.get("/learning-path")
async def learning_path(top_n: int = 10, db: Session = Depends(get_db)):
    """学习路径推荐"""
    from app.career.learning_path import LearningPathRecommender
    rec = LearningPathRecommender(db)
    return rec.recommend_learning_path(top_n=top_n)


@router.get("/tech-graph")
async def tech_graph(center: str = "", db: Session = Depends(get_db)):
    """技术关联图谱数据"""
    from app.career.tech_graph import TechGraphService
    svc = TechGraphService(db)
    if center:
        return svc.get_graph_data(center_tech=center)
    return svc.get_graph_data()


@router.get("/tech-graph/suggest")
async def tech_suggest(tech: str = "", db: Session = Depends(get_db)):
    """推荐关联技术"""
    from app.career.tech_graph import TechGraphService
    svc = TechGraphService(db)
    return svc.suggest_related_techs(tech)


@router.post("/tech-graph/build")
async def build_tech_graph(db: Session = Depends(get_db)):
    """手动构建技术图谱"""
    from app.career.tech_graph import TechGraphService
    svc = TechGraphService(db)
    count = svc.build_tech_graph()
    return {"ok": True, "new_relations": count}


@router.post("/performance-summary")
async def performance_summary(db: Session = Depends(get_db)):
    """生成绩效汇报摘要"""
    from app.career.achievement import AchievementService
    svc = AchievementService(db)
    return svc.generate_performance_summary()


@router.get("/skill-decay")
async def skill_decay(db: Session = Depends(get_db)):
    """检测技能衰减"""
    from app.career.skill_profile import SkillProfileService
    svc = SkillProfileService(db)
    return svc.detect_skill_decay()


# ============================================================
# 市场核心技术 + 技能评估
# ============================================================

@router.get("/core-techs")
async def core_technologies(db: Session = Depends(get_db)):
    """获取市场核心主流技术列表（含用户掌握情况）"""
    from app.career.skill_assessment import SkillAssessmentService
    svc = SkillAssessmentService(db)
    return svc.get_core_technologies()


@router.post("/assessment/{tech_name}/generate")
async def generate_assessment(tech_name: str, db: Session = Depends(get_db)):
    """为指定技术生成评估题目"""
    from app.career.skill_assessment import SkillAssessmentService
    svc = SkillAssessmentService(db)
    result = await svc.generate_assessment(tech_name)
    return result


@router.post("/assessment/{tech_name}/evaluate")
async def evaluate_assessment(
    tech_name: str,
    data: AssessmentSubmit,
    db: Session = Depends(get_db),
):
    """评估用户答题，给出市场对比评价和学习建议"""
    from app.career.skill_assessment import SkillAssessmentService
    svc = SkillAssessmentService(db)
    result = await svc.evaluate_answers(
        tech_name,
        [{"id": a.id, "selected": a.selected} for a in data.answers],
        data.questions,
    )
    return result


@router.post("/skills/add")
async def add_skill_manual(data: SkillInput, db: Session = Depends(get_db)):
    """手动添加技能（含前端输入）"""
    from app.career.skill_profile import SkillProfileService
    svc = SkillProfileService(db)
    skill = svc.manual_update_skill(
        name=data.name,
        proficiency=data.proficiency,
        category=data.category,
    )
    return {"ok": True, "skill_id": skill.id, "name": skill.name}


@router.delete("/skills/{skill_id}")
async def delete_skill(skill_id: int, db: Session = Depends(get_db)):
    """删除指定技能"""
    from app.models import UserSkill
    skill = db.query(UserSkill).filter(UserSkill.id == skill_id).first()
    if not skill:
        return {"ok": False, "error": "技能不存在"}
    db.delete(skill)
    db.commit()
    return {"ok": True, "skill_id": skill_id}


# ============================================================
# 技术趋势 + 薪资模拟
# ============================================================

@router.get("/tech-trend/{tech_name}")
async def tech_trend(tech_name: str, db: Session = Depends(get_db)):
    """获取技术的市场热度趋势（月度JD需求数据）"""
    from app.career.learning_path import LearningPathRecommender
    rec = LearningPathRecommender(db)
    return rec.get_market_trend(tech_name)


@router.get("/core-techs-trends")
async def core_techs_trends(db: Session = Depends(get_db)):
    """批量获取所有核心技术的趋势指示器（上升/稳定/下降）"""
    from app.career.skill_assessment import CORE_TECHNOLOGIES
    from app.career.learning_path import LearningPathRecommender
    rec = LearningPathRecommender(db)
    result = {}
    for tech in CORE_TECHNOLOGIES:
        trend_data = rec.get_market_trend(tech["name"])
        monthly = trend_data.get("monthly_demand", {})
        values = list(monthly.values()) if monthly else []
        if len(values) >= 2:
            recent = sum(values[-2:]) / 2
            earlier = sum(values[:2]) / 2
            if recent > earlier * 1.2:
                result[tech["name"]] = "rising"
            elif recent < earlier * 0.8:
                result[tech["name"]] = "falling"
            else:
                result[tech["name"]] = "stable"
        else:
            result[tech["name"]] = "new"
    return result


class SalarySimulateInput(BaseModel):
    skills: list[str]


class TechExplainInput(BaseModel):
    term: str


def _compute_skill_tiers(user_skill_names: set) -> dict:
    """计算用户技能覆盖的层级"""
    from app.career.skill_assessment import CORE_TECHNOLOGIES
    tiers = {1: [], 2: [], 3: [], 4: []}
    for tech in CORE_TECHNOLOGIES:
        if tech["name"].lower() in user_skill_names:
            tiers[tech["tier"]].append(tech["name"])
    return tiers


def _tier_level_label(tier_skills: dict) -> str:
    """根据层级覆盖情况返回最高级别标签"""
    max_tier = 1
    for t in [4, 3, 2]:
        if tier_skills.get(t):
            max_tier = t
            break
    return {1: "L1", 2: "L1+L2", 3: "L1+L2+L3", 4: "L1+L2+L3+L4"}.get(max_tier, "L1")


def _extract_salaries_from_text(text: str) -> list[dict]:
    """用正则从文本中提取薪资数据（仅提取真实数字，不做任何推测）"""
    salaries = []
    # 四组模式：Xk-Yk / X-Y千 / X-Y万/月 / X~Yk
    patterns = [
        r'(\d+)\s*[kK]\s*[-~\u2013]\s*(\d+)\s*[kK]',          # 8k-15k, 8K~15K
        r'(\d+)\s*[-~\u2013]\s*(\d+)\s*[千仟]',                  # 8千-15千
        r'(\d+(?:\.\d+)?)\s*[-~\u2013]\s*(\d+(?:\.\d+)?)\s*万[/\uff0f]?月',  # 0.8万-1.5万/月
        r'月薪\s*(\d+)\s*[-~\u2013]\s*(\d+)',                    # 月薪 8000-15000
    ]
    for pattern in patterns:
        for m in re.finditer(pattern, text):
            try:
                low, high = float(m.group(1)), float(m.group(2))
                # 万/月 → k
                if '万' in m.group(0):
                    low, high = low * 10, high * 10
                # 月薪后跟4-5位数(元) → k
                elif '月薪' in m.group(0) and low >= 1000:
                    low, high = low / 1000, high / 1000
                if 2 <= low < high <= 200:
                    salaries.append({"min": low, "max": high, "avg": (low + high) / 2})
            except (ValueError, IndexError):
                continue
    return salaries


async def _search_real_salaries(web, queries: list[str], max_per_query: int = 5) -> tuple[list[dict], list[str]]:
    """联网搜索真实薪资数据（仅用正则提取，不用LLM）"""
    all_salaries = []
    source_urls = []
    for q in queries:
        try:
            results = await web.search(q, max_results=max_per_query)
            for r in results:
                snippet = r.get("snippet", "")
                found = _extract_salaries_from_text(snippet)
                if found:
                    all_salaries.extend(found)
                    if r.get("url"):
                        source_urls.append(r["url"])
        except Exception as e:
            logger.warning(f"[薪资搜索] 查询'{q}'失败: {e}")
    return all_salaries, source_urls


@router.post("/salary-simulate")
async def salary_simulate(data: SalarySimulateInput, db: Session = Depends(get_db)):
    """技能组合薪资模拟：从SalarySurvey数据库读取真实薪资数据，LLM智能分析合理区间"""
    from app.models import JobDescription, SalarySurvey
    from app.career.skill_assessment import CORE_TECHNOLOGIES

    # 确保种子数据已入库
    from app.services.salary_collector import seed_salary_data, analyze_salary_with_llm
    seed_salary_data(db)

    user_skills = {s.strip().lower() for s in data.skills}
    tier_skills = _compute_skill_tiers(user_skills)
    level_label = _tier_level_label(tier_skills)
    max_tier = max([t for t, v in tier_skills.items() if v], default=1)

    matched_salaries = []          # 匹配到的真实薪资数据点
    all_salaries = []              # 所有JD薪资（用于回退）
    job_samples_by_level = {"初级": [], "中级": [], "高级": []}
    web_source_urls = []           # 数据来源URL
    data_point_count = 0           # 真实数据点数
    db_platforms = set()           # 数据库来源平台

    # === 第1步：从SalarySurvey数据库读取薪资数据 ===
    # 根据用户技能层级映射到对应岗位
    JOB_LEVEL_MAP = {
        1: [("AI工程师", "应届生"), ("AI工程师", "不限")],
        2: [("AI工程师", "不限"), ("机器学习工程师", "不限")],
        3: [("算法工程师", "不限"), ("机器学习工程师", "不限")],
        4: [("深度学习工程师", "不限"), ("算法工程师", "不限")],
    }
    queries = JOB_LEVEL_MAP.get(max_tier, JOB_LEVEL_MAP[1])
    for job_title, exp_level in queries:
        filters = [SalarySurvey.job_title == job_title]
        if exp_level != "不限":
            filters.append(SalarySurvey.experience_level == exp_level)
        surveys = db.query(SalarySurvey).filter(*filters).all()
        for s in surveys:
            db_platforms.add(s.platform)
            if s.salary_min_k and s.salary_max_k:
                avg = (s.salary_min_k + s.salary_max_k) / 2
                matched_salaries.append(avg)
                data_point_count += 1
                if s.source_url and len(web_source_urls) < 5:
                    web_source_urls.append(s.source_url)
            elif s.avg_salary_k:
                matched_salaries.append(s.avg_salary_k)
                data_point_count += 1

    # === 第2步：本地JD数据库匹配（补充数据） ===
    jds = db.query(JobDescription).all()
    for jd in jds:
        try:
            jd_skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
        except (json.JSONDecodeError, TypeError):
            jd_skills = []
        jd_skills_lower = {s.strip().lower() for s in jd_skills}

        salary = None
        if jd.salary_range:
            match = re.search(r'(\d+)[kK]?\s*[-~\u81f3]\s*(\d+)[kK]?', jd.salary_range)
            if match:
                salary = (float(match.group(1)) + float(match.group(2))) / 2
        if salary:
            all_salaries.append(salary)
            overlap = user_skills & jd_skills_lower
            if len(overlap) >= max(1, len(user_skills) * 0.3):
                if not matched_salaries:
                    matched_salaries.append(salary)
                    data_point_count += 1
                if len(jd_skills) <= 5:
                    level_key = "初级"
                elif len(jd_skills) <= 9:
                    level_key = "中级"
                else:
                    level_key = "高级"
                if len(job_samples_by_level[level_key]) < 3:
                    job_samples_by_level[level_key].append({
                        "title": jd.title or "AI岗位",
                        "salary": jd.salary_range or "",
                        "skills": jd_skills[:6],
                    })

    # === 第3步：无真实数据时明确告知（不编造任何数字） ===
    if not matched_salaries:
        if all_salaries:
            matched_salaries = all_salaries[:20]
            data_source_note = f"本地JD数据库（{len(all_salaries)}条记录）"
            verified_by_web = False
        else:
            return {
                "error": "未找到与当前技能组合匹配的真实薪资数据。",
                "suggestion": "建议尝试：1) 减少勾选技能数量 2) 选择更常见的技能组合 3) 在管理后台触发薪资数据采集",
                "data_source": "无数据",
                "verified_by_web": False,
                "matched_jds": 0,
                "skill_count": len(data.skills),
                "level_label": level_label,
                "tier_coverage": {f"L{t}": len(v) for t, v in tier_skills.items() if v},
            }
    else:
        if db_platforms:
            platforms_str = "、".join(db_platforms)
            data_source_note = f"数据库真实数据（来源：{platforms_str}，{data_point_count}个数据点）"
            verified_by_web = True
        else:
            data_source_note = f"本地JD数据库（{data_point_count}条匹配）"
            verified_by_web = False

    # === 第4步：基于真实数据计算统计值 ===
    matched_salaries.sort()
    n = len(matched_salaries)
    raw_conservative = round(matched_salaries[int(n * 0.2)] if n >= 5 else matched_salaries[0] * 0.85, 1)
    raw_median = round(matched_salaries[n // 2], 1)
    raw_optimistic = round(matched_salaries[int(n * 0.8)] if n >= 5 else matched_salaries[-1] * 1.15, 1)

    # === 第4.5步：LLM智能分析修正 ===
    llm_result = await analyze_salary_with_llm(db)
    llm_tiers = llm_result.get("tiers", {})
    llm_tier_key = f"L{max_tier}"
    llm_tier = llm_tiers.get(llm_tier_key)
    llm_used = False

    if llm_tier and "salary_min_k" in llm_tier:
        # 使用LLM分析的合理区间修正原始数据
        llm_min = float(llm_tier["salary_min_k"])
        llm_max = float(llm_tier["salary_max_k"])
        llm_med = float(llm_tier.get("median_k", (llm_min + llm_max) / 2))
        # 保守值：取原始值和LLM下限的较大值
        conservative = max(raw_conservative, llm_min)
        # 中位数：优先用LLM中位数
        median = llm_med
        # 乐观值：取原始值和LLM上限的较小值
        optimistic = min(raw_optimistic, llm_max)
        llm_used = True
        data_source_note += f"，经LLM智能分析修正"
    else:
        conservative = raw_conservative
        median = raw_median
        optimistic = raw_optimistic

    # 构建分层岗位样本（仅来自真实数据）
    job_samples = []
    for level in ["初级", "中级", "高级"]:
        samples = job_samples_by_level[level]
        if samples:
            job_samples.append(samples[0])

    # 薪资提升建议（仅基于本地JD真实数据）
    suggestions = []
    if matched_salaries:
        avg_salary = sum(matched_salaries) / len(matched_salaries)
        for tech in CORE_TECHNOLOGIES:
            if tech["name"].lower() not in user_skills and tech["demand"] in ("高", "中"):
                test_skills = user_skills | {tech["name"].lower()}
                test_matched = []
                for jd in jds:
                    try:
                        jd_skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
                    except (json.JSONDecodeError, TypeError):
                        jd_skills = []
                    jd_skills_lower = {s.strip().lower() for s in jd_skills}
                    overlap = test_skills & jd_skills_lower
                    if len(overlap) >= max(1, len(test_skills) * 0.3):
                        if jd.salary_range:
                            m = re.search(r'(\d+)[kK]?\s*[-~至]\s*(\d+)[kK]?', jd.salary_range)
                            if m:
                                test_matched.append((float(m.group(1)) + float(m.group(2))) / 2)
                if test_matched:
                    new_avg = sum(test_matched) / len(test_matched)
                    boost = round(new_avg - avg_salary, 1)
                    if boost > 1:
                        suggestions.append({"tech": tech["name"], "boost": boost})
        suggestions.sort(key=lambda x: x["boost"], reverse=True)

    return {
        "conservative": f"{conservative}k",
        "median": f"{median}k",
        "optimistic": f"{optimistic}k",
        "avg_salary": round(sum(matched_salaries) / len(matched_salaries), 1) if matched_salaries else 0,
        "matched_jds": len(matched_salaries),
        "data_points": data_point_count,
        "total_jds": len(jds),
        "skill_count": len(data.skills),
        "level_label": level_label,
        "tier_coverage": {f"L{t}": len(v) for t, v in tier_skills.items() if v},
        "web_search_used": bool(db_platforms),
        "verified_by_web": verified_by_web,
        "data_source": data_source_note,
        "llm_refined": llm_used,
        "llm_analysis": llm_tier.get("analysis", "") if llm_tier else None,
        "llm_overall": llm_result.get("overall_analysis", ""),
        "llm_insights": llm_result.get("insights", []),
        "source_urls": web_source_urls[:5],
        "job_samples": job_samples[:5],
        "suggestions": suggestions[:5],
    }


# ============================================================
# 技能详情 + AI智能体解释
# ============================================================

@router.get("/tech-detail/{tech_name}")
async def tech_detail(tech_name: str, db: Session = Depends(get_db)):
    """获取技术详情：子模块列表 + 学习资源（联网搜索 + LLM生成）"""
    from app.services.web_search import get_web_search
    from app.services.llm_client import LLMClient

    web = get_web_search()
    # 联网搜索该技术的最新学习资料
    search_results = await web.search(f"{tech_name} 学习路线 教程 子模块 2025", max_results=5)
    context = "\n".join([f"- {r['title']}: {r['snippet']}" for r in search_results if r.get("snippet")])

    llm = LLMClient(db)
    result = await llm.call_llm_json(
        prompt=f"""你是一位资深AI技术导师。请为用户详细介绍技术「{tech_name}」的学习内容。

参考资料（来自联网搜索）：
{context}

请按以下JSON格式输出：
{{
  "overview": "技术概述（2-3句话说明该技术是什么、应用场景）",
  "sub_modules": {{
    "basic": ["必学模块1", "必学模块2", "必学模块3", "必学模块4"],
    "intermediate": ["进阶模块1", "进阶模块2", "进阶模块3"],
    "advanced": ["高级模块1", "高级模块2"]
  }},
  "resources": ["推荐学习资源1（书籍/课程/文档）", "推荐学习资源2", "推荐学习资源3"]
}}

每个模块应该是具体的技术名词或知识点，尽量简短。""",
        system_prompt="你是一位专业的AI技术导师，请给出实用的学习建议。",
        purpose="tech_detail",
    )
    return result


@router.post("/tech-explain")
async def tech_explain(data: TechExplainInput, db: Session = Depends(get_db)):
    """AI智能体联网解释技术名词"""
    from app.services.web_search import get_web_search
    from app.services.llm_client import LLMClient

    term = data.term
    web = get_web_search()
    search_results = await web.search(f"{term} AI 技术解释 应用", max_results=5)

    context = "\n".join([f"- {r['title']}: {r['snippet']}" for r in search_results if r.get("snippet")])
    sources = [{"title": r["title"], "url": r["url"]} for r in search_results if r.get("url")][:3]

    llm = LLMClient(db)
    result = await llm.call_llm_json(
        prompt=f"""你是一位AI技术科普专家。请为用户解释技术名词「{term}」。

参考资料（来自联网搜索）：
{context}

请按JSON格式输出：
{{
  "term": "{term}",
  "explanation": "通俗易懂的解释（3-5句话，包含是什么、为什么重要、怎么用）",
  "applications": ["实际应用场景1", "实际应用场景2", "实际应用场景3"]
}}
""",
        system_prompt="你是一位擅长用通俗语言解释复杂技术概念的专家。",
        purpose="tech_explain",
    )
    result["sources"] = sources
    return result


# ============================================================
# 岗位匹配度分析
# ============================================================

@router.get("/job-match")
async def job_match(db: Session = Depends(get_db)):
    """计算用户技能画像与JD库的整体匹配度（无本地JD时联网搜索补充）"""
    from app.models import UserSkill, JobDescription

    user_skills = db.query(UserSkill).all()
    user_skill_names = {s.name.lower() for s in user_skills}
    jds = db.query(JobDescription).all()

    # 本地有JD数据时，使用准确算法
    if jds:
        total_required_skills = 0
        total_matched_skills = 0
        skill_frequency = {}
        matched_jd_count = 0

        for jd in jds:
            try:
                jd_skills = json.loads(jd.skill_requirements) if jd.skill_requirements else []
            except (json.JSONDecodeError, TypeError):
                jd_skills = []
            if not jd_skills:
                continue
            jd_skills_lower = {s.strip().lower() for s in jd_skills}
            total_required_skills += len(jd_skills_lower)
            overlap = user_skill_names & jd_skills_lower
            total_matched_skills += len(overlap)
            if len(overlap) >= max(1, len(jd_skills_lower) * 0.3):
                matched_jd_count += 1
            for s in jd_skills_lower - user_skill_names:
                skill_frequency[s] = skill_frequency.get(s, 0) + 1

        match_pct = round((total_matched_skills / max(total_required_skills, 1)) * 100, 1)
        strengths = []
        for s in user_skill_names:
            count = sum(1 for jd in jds
                        if s in {sk.strip().lower() for sk in (json.loads(jd.skill_requirements) if jd.skill_requirements else [])})
            if count > 0:
                strengths.append((s, count))
        strengths.sort(key=lambda x: x[1], reverse=True)
        strength_names = [s[0] for s in strengths[:5]]
        gaps = sorted(skill_frequency.items(), key=lambda x: x[1], reverse=True)[:5]
        gap_list = [{"name": name, "frequency": freq} for name, freq in gaps]

        return {
            "match_pct": match_pct,
            "total_jds": len(jds),
            "matched_jds": matched_jd_count,
            "strengths": strength_names,
            "gaps": gap_list,
            "data_source": "本地招聘数据库",
            "verified_by_web": False,
        }

    # 本地无JD时，使用LLM知识分析匹配度（联网搜索作为增强，失败时仍用LLM）
    if not user_skills:
        return {
            "match_pct": 0,
            "total_jds": 0,
            "strengths": [],
            "gaps": [],
            "message": "暂无技能数据。请先添加您的技能，然后进行岗位匹配分析。",
        }

    try:
        from app.services.web_search import get_web_search
        from app.services.llm_client import LLMClient

        web = get_web_search()
        skills_str = ", ".join([s.name for s in user_skills[:8]])
        search_context = ""
        data_source = "LLM知识（未联网验证，可能不准确）"
        verified_by_web = False

        # 尝试联网搜索增强（cn.bing.com）
        try:
            search_results = await web.search(
                f"AI人工智能工程师 {skills_str} 招聘 月薪 薪资范围 2025",
                max_results=5
            )
            if search_results:
                search_context = "\n".join([f"- {r['title']}: {r['snippet']}" for r in search_results if r.get("snippet")])
                data_source = "cn.bing.com联网搜索+LLM分析"
                verified_by_web = True
        except Exception as e:
            logger.warning(f"[岗位匹配] 联网搜索失败: {e}")

        llm = LLMClient(db)
        if search_context:
            prompt = f"""你是一位AI行业招聘分析专家。根据以下搜索结果和用户技能，分析岗位匹配度。

## 用户技能
{skills_str}

## 招聘市场信息（联网搜索）
{search_context}

## 输出要求
请按JSON格式输出：
{{
  "match_pct": 匹配百分比(0-100),
  "strengths": ["用户技能中符合市场需求的技能1", "技能2", ...],
  "gaps": [{{"name": "缺失技能1", "frequency": "描述市场需求强度"}}, ...],
  "analysis": "简要分析说明（1-2句）"
}}
gaps最多5个，strengths最多5个。"""
        else:
            # 无搜索结果，使用LLM内置知识
            prompt = f"""你是一位AI行业招聘分析专家。请根据你的专业知识，分析用户技能画像与当前AI行业（2025年）市场需求的匹配度。

## 用户掌握的技能
{skills_str}

## 2025年AI行业主流岗位要求（参考）
- AI应用开发工程师: Python, FastAPI, Prompt Engineering, RAG, Agent框架, Docker
- 大模型算法工程师: LLM基础原理, 模型微调, 深度学习框架, 数学基础
- AI产品经理: Prompt Engineering, LLM基础原理, 低代码平台, 数据分析
- MLOps工程师: Docker/K8s, 模型部署, 模型量化, 可观测性

## 输出要求
请基于2025年AI行业招聘市场实际情况，按JSON格式输出：
{{
  "match_pct": 匹配百分比(0-100)，基于技能覆盖率计算,
  "strengths": ["用户技能中符合市场需求的技能（最多5个）"],
  "gaps": [{{"name": "缺失的关键技能", "frequency": "高频需求/中等需求"}}, ...],
  "analysis": "简要分析（1-2句，说明匹配情况和最需要补充的技能方向）"
}}
gaps最多5个，strengths最多5个。match_pct根据用户技能覆盖主流岗位核心要求的比例计算。"""

        result = await llm.call_llm_json(
            prompt=prompt,
            system_prompt="你是专业的AI行业招聘分析师。请基于真实的行业知识和数据进行分析，不要编造不存在的职位或技能。",
            purpose="job_match_analysis",
        )
        return {
            "match_pct": result.get("match_pct", 0),
            "total_jds": 0,
            "strengths": result.get("strengths", []),
            "gaps": result.get("gaps", []),
            "analysis": result.get("analysis", ""),
            "data_source": data_source,
            "verified_by_web": verified_by_web,
        }
    except Exception as e:
        logger.warning(f"[岗位匹配] 分析失败: {e}")
        return {
            "match_pct": 0,
            "total_jds": 0,
            "strengths": [],
            "gaps": [],
            "message": f"分析失败: {str(e)[:100]}",
        }


# ============================================================
# 面试准备清单
# ============================================================

@router.get("/interview-prep")
async def interview_prep(tech_area: str = "", db: Session = Depends(get_db)):
    """根据技术方向生成面试高频考点和题目"""
    from app.services.llm_client import LLMClient

    llm = LLMClient(db)
    area = tech_area or "AI工程师"

    result = await llm.call_llm_json(
        prompt=f"""你是一位资深AI行业面试官。请为应聘「{area}」岗位的候选人生成面试准备清单。

请按JSON格式输出：
{{
  "key_topics": ["高频考点1", "高频考点2", "高频考点3", "高频考点4", "高频考点5"],
  "questions": [
    {{
      "question": "面试问题",
      "difficulty": "基础/中等/困难",
      "hint": "回答要点提示"
    }}
  ],
  "tips": "面试准备建议（2-3句话）"
}}

请生成5个高频考点和8道面试题（覆盖基础到困难）。""",
        system_prompt="你是一位经验丰富的AI行业面试官。",
        purpose="interview_prep",
    )
    return result


# ============================================================
# 技能分级体系（L1-L4 职业等级）
# ============================================================

@router.get("/skill-tiers")
async def skill_tiers(db: Session = Depends(get_db)):
    """获取技能分级信息（L1-L4）和各层级薪资区间（LLM智能分析）"""
    from app.career.skill_assessment import CORE_TECHNOLOGIES
    from app.models import UserSkill
    from app.services.salary_collector import analyze_salary_with_llm

    user_skills = {s.name: s.proficiency for s in db.query(UserSkill).all()}

    # === LLM智能薪资分析 ===
    llm_result = await analyze_salary_with_llm(db)
    llm_tiers = llm_result.get("tiers", {})

    tiers = {1: [], 2: [], 3: [], 4: []}
    for tech in CORE_TECHNOLOGIES:
        tier = tech.get("tier", 2)
        item = dict(tech)
        item["user_proficiency"] = user_skills.get(tech["name"], 0)
        item["user_has"] = tech["name"] in user_skills
        tiers[tier].append(item)

    # 基于职业层级的薪资区间估算
    # 算�~�：基础薪资 + Σ(已掌握技能 × salary_boost_pct × proficiency / 5)
    # 基于LLM分析的真实薪资基准（替代硬编码）
    llm_l1 = llm_tiers.get("L1", {})
    base_salary = {
        1: {
            "conservative": float(llm_l1.get("salary_min_k", 15)),
            "median": float(llm_l1.get("median_k", 18.4)),
            "optimistic": float(llm_l1.get("salary_max_k", 20)),
        },
    }

    def calc_tier_salary(up_to_tier: int) -> dict:
        """计算掌握到某一层级所有技能的薪资区间（基于LLM真实数据）"""
        # 优先使用LLM分析的真实层级薪资
        llm_tier_key = f"L{up_to_tier}"
        llm_tier = llm_tiers.get(llm_tier_key)
        if llm_tier and "salary_min_k" in llm_tier:
            conservative = float(llm_tier["salary_min_k"])
            median_val = float(llm_tier.get("median_k", (conservative + float(llm_tier["salary_max_k"])) / 2))
            optimistic = float(llm_tier["salary_max_k"])
            total_hours = 0
            for t in range(1, up_to_tier + 1):
                for tech in tiers.get(t, []):
                    prof = min(user_skills.get(tech["name"], 0), 5)
                    total_hours += tech.get("learning_hours", 0) * (5 - prof) / 5
            return {
                "conservative": f"{conservative}k",
                "median": f"{median_val}k",
                "optimistic": f"{optimistic}k",
                "conservative_num": conservative,
                "median_num": median_val,
                "optimistic_num": optimistic,
                "remaining_hours": round(total_hours, 0),
                "llm_analysis": llm_tier.get("analysis", ""),
            }
        # 回退：传统boost百分比计算
        total_boost = 0
        total_hours = 0
        for t in range(1, up_to_tier + 1):
            for tech in tiers.get(t, []):
                prof = min(user_skills.get(tech["name"], 0), 5)
                if prof > 0:
                    total_boost += tech.get("salary_boost_pct", 0) * prof / 5
                total_hours += tech.get("learning_hours", 0) * (5 - prof) / 5

        synergy = 1.0 + (up_to_tier - 1) * 0.15
        boost_multiplier = 1 + total_boost / 100 * synergy
        conservative = round(base_salary[1]["conservative"] * boost_multiplier, 1)
        median = round(base_salary[1]["median"] * boost_multiplier * 1.15, 1)
        optimistic = round(base_salary[1]["optimistic"] * boost_multiplier * 1.35, 1)
        return {
            "conservative": f"{conservative}k",
            "median": f"{median}k",
            "optimistic": f"{optimistic}k",
            "conservative_num": conservative,
            "median_num": median,
            "optimistic_num": optimistic,
            "remaining_hours": round(total_hours, 0),
        }

    tier_descriptions = {
        1: {"name": "L1-必会技能", "description": "AI行业入门基础，必须掌握才能胜任基本岗位",
             "icon": "🔧", "color": "#16a34a"},
        2: {"name": "L2-薪资增长", "description": "掌握后可带来30%-80%的薪资增长",
             "icon": "📈", "color": "#2563eb"},
        3: {"name": "L3-拓展技能", "description": "拓展职业边界，增强综合竞争力",
             "icon": "🔬", "color": "#9333ea"},
        4: {"name": "L4-热门新技术", "description": "行业前沿，掌握后可抢占未来赛道先机",
             "icon": "🚀", "color": "#ea580c"},
    }

    tier_stats = {}
    for t in [1, 2, 3, 4]:
        mastered = sum(1 for tech in tiers[t] if tech["user_has"] and tech["user_proficiency"] >= 3)
        total = len(tiers[t])
        tier_stats[str(t)] = {
            **tier_descriptions[t],
            "techs": tiers[t],
            "total_count": total,
            "mastered_count": mastered,
            "mastery_pct": round(mastered / total * 100, 1) if total > 0 else 0,
            "salary_range": calc_tier_salary(t),
        }

    cumulative_salary = {
        "L1_mastered": calc_tier_salary(1),
        "L1_L2_mastered": calc_tier_salary(2),
        "L1_L2_L3_mastered": calc_tier_salary(3),
        "all_mastered": calc_tier_salary(4),
    }

    return {
        "tiers": tier_stats,
        "cumulative_salary": cumulative_salary,
        "total_skills": len(CORE_TECHNOLOGIES),
        "user_total_skills": len(user_skills),
    }


# ============================================================
# 技能ROI评�~T
# ============================================================

@router.get("/skill-roi")
async def skill_roi(db: Session = Depends(get_db)):
    """技能性价比评估（基于市场真实技术 + LLM智能薪资分析）"""
    from app.career.skill_assessment import CORE_TECHNOLOGIES
    from app.models import UserSkill
    from app.services.salary_collector import analyze_salary_with_llm

    user_skills = {s.name: s.proficiency for s in db.query(UserSkill).all()}

    # === LLM智能薪资分析 ===
    llm_result = await analyze_salary_with_llm(db)
    llm_tiers = llm_result.get("tiers", {})

    # 市场需求权重系数
    DEMAND_WEIGHT = {"高": 1.5, "中": 1.0, "低": 0.7}
    # 基于LLM分析的真实薪资基准
    llm_l1 = llm_tiers.get("L1", {})
    BASE_SALARY = float(llm_l1.get("median_k", 18.4))

    # 计算已掌握L1基础技能带来的基础薪资系数
    base_boost = 0
    for tech in CORE_TECHNOLOGIES:
        if tech["tier"] == 1:
            prof = min(user_skills.get(tech["name"], 0), 5)
            if prof > 0:
                base_boost += tech.get("salary_boost_pct", 0) * prof / 5
    base_synergy = 1.0
    current_base_salary = round(BASE_SALARY * (1 + base_boost / 100 * base_synergy), 1)

    recommendations = []
    for tech in CORE_TECHNOLOGIES:
        if tech["tier"] == 1:
            continue  # L1基础技能不进入性价比排序
        current_prof = user_skills.get(tech["name"], 0)
        if current_prof >= 4:
            continue

        learning_hours = tech.get("learning_hours", 100)
        salary_boost_pct = tech.get("salary_boost_pct", 15)
        irreplaceability = tech.get("irreplaceability", 5)
        demand = tech.get("demand", "中")

        remaining_factor = (5 - current_prof) / 5
        remaining_hours = round(learning_hours * remaining_factor)

        # 三维度性价比核心公式
        demand_weight = DEMAND_WEIGHT.get(demand, 1.0)
        irreplaceability_factor = irreplaceability / 5
        cost_effectiveness = round(
            (salary_boost_pct * demand_weight * irreplaceability_factor) / max(remaining_hours, 1) * 10, 2)

        # === 学习该技能后的薪资涨幅（基于LLM真实层级数据） ===
        tech_tier = tech["tier"]
        llm_tier_key = f"L{tech_tier}"
        llm_tier = llm_tiers.get(llm_tier_key)

        if llm_tier and "median_k" in llm_tier:
            # 使用LLM分析的真实层级薪资中位数作为学后薪资
            target_median = float(llm_tier["median_k"])
            target_min = float(llm_tier.get("salary_min_k", target_median * 0.8))
            target_max = float(llm_tier.get("salary_max_k", target_median * 1.2))
            # 学后薪资：当前薪资向目标层级中位数靠近（按学习进度比例）
            progress_ratio = (max(current_prof, 4) - current_prof) / max(5 - current_prof, 1)
            salary_after = round(current_base_salary + (target_median - current_base_salary) * progress_ratio, 1)
            salary_after_conservative = round(current_base_salary + (target_min - current_base_salary) * progress_ratio, 1)
            salary_after_optimistic = round(current_base_salary + (target_max - current_base_salary) * progress_ratio, 1)
        else:
            # 回退：传统boost百分比
            new_prof = max(current_prof, 4)
            this_skill_boost = salary_boost_pct * new_prof / 5
            tier_synergy = 1.0 + (tech_tier - 1) * 0.15
            salary_after = round(
                current_base_salary * (1 + (base_boost + this_skill_boost) / 100 * tier_synergy / base_synergy), 1)
            salary_after_conservative = round(salary_after * 0.85, 1)
            salary_after_optimistic = round(salary_after * 1.15, 1)

        salary_increase = round(salary_after - current_base_salary, 1)
        salary_increase_pct = round((salary_after - current_base_salary) / max(current_base_salary, 1) * 100, 1)

        # LLM涨薪区间
        salary_range_after = f"{salary_after_conservative}-{salary_after_optimistic}k"
        llm_analysis_text = llm_tier.get("analysis", "") if llm_tier else ""

        recommendations.append({
            "name": tech["name"],
            "tier": tech["tier"],
            "tier_name": tech.get("tier_name", ""),
            "category": tech["category"],
            "market_demand": demand,
            "current_level": current_prof,
            "learning_hours": learning_hours,
            "remaining_hours": remaining_hours,
            "salary_boost_pct": salary_boost_pct,
            "irreplaceability": irreplaceability,
            "cost_effectiveness": cost_effectiveness,
            "salary_after_learning": f"{salary_after}k",
            "salary_range_after": salary_range_after,
            "salary_after_conservative": f"{salary_after_conservative}k",
            "salary_after_optimistic": f"{salary_after_optimistic}k",
            "salary_increase": f"+{salary_increase}k",
            "salary_increase_pct": f"+{salary_increase_pct}%",
            "llm_analysis": llm_analysis_text,
            "description": tech.get("description", ""),
            "recommendation": "",
        })

    recommendations.sort(key=lambda x: x["cost_effectiveness"], reverse=True)

    for i, r in enumerate(recommendations):
        if i < 3:
            r["recommendation"] = "⭐ 强烈推荐（高性价比）"
        elif i < 8:
            r["recommendation"] = "👍 推荐学习"
        elif i < 15:
            r["recommendation"] = "📋 可选学习"
        else:
            r["recommendation"] = "🔮 有余力学习"

    tier_summary = {}
    for t in [2, 3, 4]:
        tier_items = [r for r in recommendations if r["tier"] == t]
        if tier_items:
            tier_summary[str(t)] = {
                "tier_name": {2: "L2-薪资增长", 3: "L3-拓展", 4: "L4-热门新"}.get(t, ""),
                "avg_ce": round(sum(r["cost_effectiveness"] for r in tier_items) / len(tier_items), 2),
                "avg_hours": round(sum(r["remaining_hours"] for r in tier_items) / len(tier_items)),
                "avg_salary_boost": round(sum(r["salary_boost_pct"] for r in tier_items) / len(tier_items), 1),
                "skill_count": len(tier_items),
            }

    best_combo = None
    if recommendations:
        top3 = recommendations[:3]
        total_hours = sum(r["remaining_hours"] for r in top3)
        total_boost = sum(r["salary_boost_pct"] for r in top3)
        best_combo = {
            "top_skills": [r["name"] for r in top3],
            "total_hours": total_hours,
            "total_salary_boost_pct": total_boost,
            "avg_ce": round(sum(r["cost_effectiveness"] for r in top3) / len(top3), 2),
            "message": f"优先学习 {'、'.join([r['name'] for r in top3[:2]])}，共需{total_hours}小时，预计带来约{total_boost}%薪资涨幅",
        }

    return {
        "base_salary": f"{current_base_salary}k",
        "base_salary_source": f"LLM分析L1基准（{BASE_SALARY}K/月）",
        "recommendations": recommendations[:20],
        "tier_summary": tier_summary,
        "best_combo": best_combo,
        "total_analyzed": len(recommendations),
        "llm_tiers": {
            f"L{k}": {
                "salary_min_k": v.get("salary_min_k"),
                "salary_max_k": v.get("salary_max_k"),
                "median_k": v.get("median_k"),
            }
            for k, v in llm_tiers.items()
        },
        "llm_overall": llm_result.get("overall_analysis", ""),
    }


@router.get("/tier-salary")
async def tier_salary(db: Session = Depends(get_db)):
    """层级薪资区间：从SalarySurvey数据库读取真实薪资数据，LLM智能分析合理区间"""
    from app.career.skill_assessment import CORE_TECHNOLOGIES
    from app.models import UserSkill, SalarySurvey

    # 确保种子数据已入库
    from app.services.salary_collector import seed_salary_data, analyze_salary_with_llm
    seed_salary_data(db)

    # === LLM智能薪资分析（带缓存，1小时更新） ===
    llm_result = await analyze_salary_with_llm(db)
    llm_tiers = llm_result.get("tiers", {})

    user_skills = {s.name: s.proficiency for s in db.query(UserSkill).all()}

    # 各层级技能统计
    tier_data = {}
    for tier in [1, 2, 3, 4]:
        tier_techs = [t for t in CORE_TECHNOLOGIES if t["tier"] == tier]
        tier_boost_total = 0
        tier_user_boost = 0
        for tech in tier_techs:
            boost_pct = tech.get("salary_boost_pct", 0)
            prof = min(user_skills.get(tech["name"], 0), 5)
            tier_boost_total += boost_pct
            if prof > 0:
                tier_user_boost += boost_pct * prof / 5
        tier_data[tier] = {
            "total_boost_pct": tier_boost_total,
            "user_boost_pct": round(tier_user_boost, 1),
            "skill_count": len(tier_techs),
            "user_has": sum(1 for t in tier_techs if user_skills.get(t["name"], 0) > 0),
        }

    # === 从数据库读取各层级真实薪资数据 ===
    # 层级与岗位名称映射
    TIER_JOB_MAP = {
        1: ["AI工程师"],           # L1基础 → 初级AI工程师
        2: ["AI工程师", "机器学习工程师"],  # L1+L2 → 中级
        3: ["算法工程师", "机器学习工程师"], # L1+L2+L3 → 高级
        4: ["深度学习工程师", "算法工程师"], # L1+L2+L3+L4 → 专家
    }
    # 层级与经验级别映射
    TIER_EXP_MAP = {
        1: "应届生",   # L1 → 应届生/初级
        2: "不限",     # L1+L2 → 综合
        3: "不限",     # L1+L2+L3 → 综合
        4: "不限",     # L1+L2+L3+L4 → 综合
    }

    real_salary_by_tier = {}
    for max_tier, job_titles in TIER_JOB_MAP.items():
        exp_level = TIER_EXP_MAP[max_tier]
        tier_salaries = []
        tier_urls = []
        tier_platforms = set()
        total_samples = 0

        for job_title in job_titles:
            filters = [SalarySurvey.job_title == job_title]
            if exp_level != "不限":
                filters.append(SalarySurvey.experience_level == exp_level)
            surveys = db.query(SalarySurvey).filter(*filters).all()
            for s in surveys:
                tier_platforms.add(s.platform)
                if s.salary_min_k and s.salary_max_k:
                    tier_salaries.append({"min": s.salary_min_k, "max": s.salary_max_k, "avg": (s.salary_min_k + s.salary_max_k) / 2})
                elif s.avg_salary_k:
                    tier_salaries.append({"min": s.avg_salary_k, "max": s.avg_salary_k, "avg": s.avg_salary_k})
                if s.sample_count:
                    total_samples += s.sample_count
                if s.source_url and len(tier_urls) < 3:
                    tier_urls.append(s.source_url)

        if tier_salaries:
            mins = [s["min"] for s in tier_salaries]
            maxs = [s["max"] for s in tier_salaries]
            real_salary_by_tier[max_tier] = {
                "min": round(min(mins), 1),
                "max": round(max(maxs), 1),
                "median": round(sorted([s["avg"] for s in tier_salaries])[len(tier_salaries) // 2], 1),
                "data_points": len(tier_salaries),
                "sample_count": total_samples,
                "source_urls": tier_urls,
                "platforms": list(tier_platforms),
            }

    # === 构建层级薪资展示 ===
    BASE_SALARY = 15.0  # 基准月薪(k)
    REALISTIC_MASTERY = {1: 0.65, 2: 0.35, 3: 0.40, 4: 0.25}

    levels = [
        {"tiers": [1], "label": "L1基础", "desc": "入行基础，胜任初级AI工程师岗位"},
        {"tiers": [1, 2], "label": "L1+L2", "desc": "中级工程师，具备核心技术能力"},
        {"tiers": [1, 2, 3], "label": "L1+L2+L3", "desc": "高级工程师，技术广度深度兼备"},
        {"tiers": [1, 2, 3, 4], "label": "L1+L2+L3+L4", "desc": "专家/架构师，掌握前沿技术"},
    ]

    salary_levels = []
    for lv in levels:
        max_tier = max(lv["tiers"])
        tier_synergy = 1.0 + (max_tier - 1) * 0.15
        user_boost = sum(tier_data[t]["user_boost_pct"] for t in lv["tiers"])
        user_salary = round(BASE_SALARY * (1 + user_boost / 100 * tier_synergy), 1)

        user_has_total = sum(tier_data[t]["user_has"] for t in lv["tiers"])
        total_skills = sum(tier_data[t]["skill_count"] for t in lv["tiers"])

        # 优先使用LLM智能分析的薪资区间，其次用数据库原始数据
        llm_tier_key = f"L{max_tier}"
        llm_tier = llm_tiers.get(llm_tier_key)
        real = real_salary_by_tier.get(max_tier)

        if llm_tier and "salary_min_k" in llm_tier:
            # 使用LLM分析结果
            salary_min = llm_tier["salary_min_k"]
            salary_max = llm_tier["salary_max_k"]
            llm_analysis = llm_tier.get("analysis", "")
            platforms_str = "、".join(real.get("platforms", [])) if real else "多平台"
            data_source = f"LLM智能分析（来源：{platforms_str}）"
            verified = True
            source_urls = real.get("source_urls", []) if real else []
        elif real and real["data_points"] >= 1:
            salary_min = real["min"]
            salary_max = real["max"]
            platforms_str = "、".join(real.get("platforms", []))
            sample_info = f"，{real['sample_count']}份样本" if real.get("sample_count") else ""
            data_source = f"数据库真实数据（来源：{platforms_str}{sample_info}）"
            verified = True
            source_urls = real.get("source_urls", [])
        else:
            # 无真实数据时用技能价值模型（明确标注）
            realistic_boost = sum(
                tier_data[t]["total_boost_pct"] * REALISTIC_MASTERY.get(t, 0.3)
                for t in lv["tiers"])
            salary_max = round(BASE_SALARY * (1 + realistic_boost / 100 * tier_synergy), 1)
            salary_min = round(BASE_SALARY * (1 + realistic_boost / 100 * tier_synergy * 0.55), 1)
            data_source = "技能市场价值模型估算（数据库暂无数据）"
            verified = False
            source_urls = []

        # 如果LLM分析有岗位名称，优先使用
        if llm_tier and llm_tier.get("job_titles"):
            job_titles = llm_tier["job_titles"]
        else:
            job_titles = {
                1: "初级AI工程师 / AI应用开发者",
                2: "中级AI工程师 / RAG工程师 / Agent开发者",
                3: "高级AI工程师 / AI平台架构师",
                4: "AI技术专家 / AI算法研究员 / CTO",
            }.get(max_tier, "AI工程师")

        # LLM分析中位数（如果有）
        llm_median = llm_tier.get("median_k") if llm_tier else None

        salary_levels.append({
            "label": lv["label"],
            "description": lv["desc"],
            "max_tier": max_tier,
            "salary_min": f"{salary_min}k",
            "salary_max": f"{salary_max}k",
            "salary_median": f"{llm_median}k" if llm_median else None,
            "user_current_salary": f"{user_salary}k",
            "cumulative_boost_pct": sum(tier_data[t]["total_boost_pct"] for t in lv["tiers"]),
            "user_cumulative_boost_pct": round(user_boost, 1),
            "job_titles": job_titles,
            "data_source": data_source,
            "llm_analysis": llm_tier.get("analysis", "") if llm_tier else None,
            "verified_by_web": verified,
            "source_urls": source_urls,
            "tier_coverage": f"{user_has_total}/{total_skills}",
            "tier_breakdown": [
                {
                    "tier": t,
                    "tier_name": {1: "L1-必会", 2: "L2-薪资增长", 3: "L3-拓展", 4: "L4-热门新"}.get(t, ""),
                    "user_has": tier_data[t]["user_has"],
                    "total": tier_data[t]["skill_count"],
                    "boost_pct": tier_data[t]["total_boost_pct"],
                    "user_boost_pct": tier_data[t]["user_boost_pct"],
                }
                for t in lv["tiers"]
            ],
        })

    # 当前用户层级判断
    current_max_tier = 1
    for t in [4, 3, 2]:
        if tier_data[t]["user_has"] > 0:
            current_max_tier = t
            break

    return {
        "base_salary": f"{BASE_SALARY}k",
        "current_level": current_max_tier,
        "current_level_label": {1: "L1基础", 2: "L1+L2中级", 3: "L1+L2+L3高级", 4: "L1+L2+L3+L4专家"}.get(current_max_tier, "L1"),
        "salary_levels": salary_levels,
        "web_data_found": len(real_salary_by_tier),
        "llm_analysis": {
            "overall": llm_result.get("overall_analysis", ""),
            "data_quality": llm_result.get("data_quality", ""),
            "insights": llm_result.get("insights", []),
            "outliers_removed": llm_result.get("outliers_removed", []),
            "source_count": llm_result.get("source_count", 0),
            "cached": llm_result.get("cached", False),
        },
        "tier_summary": {
            f"L{t}": {
                "skill_count": tier_data[t]["skill_count"],
                "user_has": tier_data[t]["user_has"],
                "total_boost_pct": tier_data[t]["total_boost_pct"],
                "user_boost_pct": tier_data[t]["user_boost_pct"],
            }
            for t in [1, 2, 3, 4]
        },
    }


# ============================================================
# 薪资数据管理 API
# ============================================================

@router.get("/salary-data")
async def salary_data_list(db: Session = Depends(get_db)):
    """查询数据库中的所有薪资调查数据"""
    from app.models import SalarySurvey
    from app.services.salary_collector import seed_salary_data, get_all_salary_stats

    seed_salary_data(db)
    stats = get_all_salary_stats(db)

    # 原始记录
    surveys = db.query(SalarySurvey).order_by(SalarySurvey.collected_at.desc()).all()
    raw = [{
        "id": s.id,
        "job_title": s.job_title,
        "platform": s.platform,
        "salary_range": f"{s.salary_min_k}-{s.salary_max_k}K" if s.salary_min_k and s.salary_max_k else (f"{s.avg_salary_k}K" if s.avg_salary_k else None),
        "experience_level": s.experience_level,
        "city": s.city,
        "sample_count": s.sample_count,
        "collected_at": s.collected_at.isoformat() if s.collected_at else None,
    } for s in surveys]

    return {
        "summary": stats,
        "raw_records": raw,
        "total_records": len(raw),
    }


@router.post("/salary-data/seed")
async def salary_data_seed(db: Session = Depends(get_db)):
    """手动触发种子数据入库"""
    from app.services.salary_collector import seed_salary_data
    count = seed_salary_data(db)
    return {"message": f"种子数据已写入，新增{count}条", "inserted": count}


@router.get("/salary-data/analyze")
async def salary_data_analyze(db: Session = Depends(get_db), force_refresh: bool = False):
    """触发LLM智能薪资分析（结果会缓存1小时）"""
    from app.services.salary_collector import analyze_salary_with_llm
    result = await analyze_salary_with_llm(db, force_refresh=force_refresh)
    return result


class SalaryManualInput(BaseModel):
    job_title: str
    platform: str = "boss"  # boss/liepin/51job/jobui/other
    salary_min_k: Optional[float] = None
    salary_max_k: Optional[float] = None
    avg_salary_k: Optional[float] = None
    city: str = "全国"
    experience_level: Optional[str] = None
    sample_count: Optional[int] = None
    description: Optional[str] = None
    source_url: Optional[str] = None


@router.post("/salary-data/add")
async def salary_data_add(data: SalaryManualInput, db: Session = Depends(get_db)):
    """手动添加薪资数据记录"""
    from app.models import SalarySurvey
    survey = SalarySurvey(
        job_title=data.job_title,
        platform=data.platform,
        salary_min_k=data.salary_min_k,
        salary_max_k=data.salary_max_k,
        avg_salary_k=data.avg_salary_k,
        city=data.city,
        experience_level=data.experience_level,
        sample_count=data.sample_count,
        description=data.description,
        source_url=data.source_url,
    )
    db.add(survey)
    db.commit()
    return {"message": f"已添加 {data.job_title} 薪资数据", "id": survey.id}


@router.delete("/salary-data/{record_id}")
async def salary_data_delete(record_id: int, db: Session = Depends(get_db)):
    """删除薪资数据记录"""
    from app.models import SalarySurvey
    survey = db.query(SalarySurvey).filter(SalarySurvey.id == record_id).first()
    if not survey:
        return {"error": "记录不存在"}
    db.delete(survey)
    db.commit()
    return {"message": f"已删除记录 {record_id}"}
