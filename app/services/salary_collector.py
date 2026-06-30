"""
薪资数据采集服务
从BOSS直聘/猎聘/51job/职友集等平台采集真实薪资数据，存入SalarySurvey表
支持：1)手动录入已知数据 2)通过浏览器MCP自动采集 3)API端点触发采集
"""
import json
import re
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


# ============================================================
# 已采集的真实薪资种子数据（来自浏览器MCP抓取职友集 2026-06-15）
# ============================================================
SEED_DATA = [
    {
        "job_title": "AI工程师",
        "platform": "jobui",
        "salary_min_k": 6.0,
        "salary_max_k": 50.0,
        "avg_salary_k": None,
        "median_salary_k": None,
        "sample_count": 1724,
        "city": "全国",
        "experience_level": "不限",
        "education_level": "本科",
        "salary_distribution": json.dumps({
            "6-8K": "5.1%", "8-10K": "8.8%", "10-15K": "17.9%",
            "15-20K": "18.9%", "20-30K": "***", "30-50K": "***", "50K以上": "2.1%"
        }, ensure_ascii=False),
        "description": "44.3%岗位拿￥20-50K/月，年薪￥24-60W。按学历统计，中专工资￥6.4K。按经验，应届生工资￥18.4K。地区分布主要集中在北京，上海。",
        "source_url": "https://www.jobui.com/salary/quanguo-aigongchengshi/",
    },
    {
        "job_title": "AI工程师",
        "platform": "jobui",
        "salary_min_k": 18.4,
        "salary_max_k": 18.4,
        "avg_salary_k": 18.4,
        "median_salary_k": None,
        "sample_count": None,
        "city": "全国",
        "experience_level": "应届生",
        "education_level": None,
        "salary_distribution": None,
        "description": "按经验，应届生工资￥18.4K",
        "source_url": "https://www.jobui.com/salary/quanguo-aigongchengshi/",
    },
    {
        "job_title": "算法工程师",
        "platform": "jobui",
        "salary_min_k": 6.0,
        "salary_max_k": 50.0,
        "avg_salary_k": None,
        "median_salary_k": None,
        "sample_count": None,
        "city": "全国",
        "experience_level": "不限",
        "education_level": "本科",
        "salary_distribution": json.dumps({
            "6-8K": "0.8%", "8-10K": "1.5%", "10-15K": "6.4%",
            "15-20K": "10%", "20-30K": "***", "30-50K": "***", "50K以上": "10.5%"
        }, ensure_ascii=False),
        "description": "69.9%岗位拿￥20-50K/月，年薪￥24-60W。按学历统计，中专工资￥7.0K。按经验，应届生工资￥23.0K。地区分布主要集中在北京，深圳。",
        "source_url": "https://www.jobui.com/salary/quanguo-suanfagongchengshi/",
    },
    {
        "job_title": "算法工程师",
        "platform": "jobui",
        "salary_min_k": 23.0,
        "salary_max_k": 23.0,
        "avg_salary_k": 23.0,
        "median_salary_k": None,
        "sample_count": None,
        "city": "全国",
        "experience_level": "应届生",
        "education_level": None,
        "salary_distribution": None,
        "description": "按经验，应届生工资￥23.0K",
        "source_url": "https://www.jobui.com/salary/quanguo-suanfagongchengshi/",
    },
    {
        "job_title": "机器学习工程师",
        "platform": "jobui",
        "salary_min_k": 6.0,
        "salary_max_k": 50.0,
        "avg_salary_k": None,
        "median_salary_k": None,
        "sample_count": None,
        "city": "全国",
        "experience_level": "不限",
        "education_level": None,
        "salary_distribution": json.dumps({
            "6-8K": "2.6%", "8-10K": "2.8%", "10-15K": "8.9%",
            "15-20K": "8.4%", "20-30K": "***", "30-50K": "***", "50K以上": "15%"
        }, ensure_ascii=False),
        "description": "58.1%岗位拿￥20-50K/月，年薪￥24-60W。按学历统计，中专工资￥6.1K。按经验，应届生工资￥21.1K。地区分布主要集中在北京，上海。",
        "source_url": "https://www.jobui.com/salary/quanguo-jiqixuexi/",
    },
    {
        "job_title": "机器学习工程师",
        "platform": "jobui",
        "salary_min_k": 21.1,
        "salary_max_k": 21.1,
        "avg_salary_k": 21.1,
        "median_salary_k": None,
        "sample_count": None,
        "city": "全国",
        "experience_level": "应届生",
        "education_level": None,
        "salary_distribution": None,
        "description": "按经验，应届生工资￥21.1K",
        "source_url": "https://www.jobui.com/salary/quanguo-jiqixuexi/",
    },
    {
        "job_title": "深度学习工程师",
        "platform": "jobui",
        "salary_min_k": 4.5,
        "salary_max_k": 50.0,
        "avg_salary_k": None,
        "median_salary_k": None,
        "sample_count": None,
        "city": "全国",
        "experience_level": "不限",
        "education_level": "大专",
        "salary_distribution": json.dumps({
            "4.5-6K": "2.6%", "8-10K": "2.7%", "10-15K": "7.3%",
            "15-20K": "8.9%", "20-30K": "***", "30-50K": "***", "50K以上": "13%"
        }, ensure_ascii=False),
        "description": "61.2%岗位拿￥20-50K/月，年薪￥24-60W。按学历统计，大专工资￥12.2K。按经验，应届生工资￥9.7K。地区分布主要集中在北京，深圳。",
        "source_url": "https://www.jobui.com/salary/quanguo-shenduxuexi/",
    },
    {
        "job_title": "深度学习工程师",
        "platform": "jobui",
        "salary_min_k": 9.7,
        "salary_max_k": 9.7,
        "avg_salary_k": 9.7,
        "median_salary_k": None,
        "sample_count": None,
        "city": "全国",
        "experience_level": "应届生",
        "education_level": None,
        "salary_distribution": None,
        "description": "按经验，应届生工资￥9.7K",
        "source_url": "https://www.jobui.com/salary/quanguo-shenduxuexi/",
    },
]


def seed_salary_data(db):
    """将种子数据写入数据库（幂等操作：已存在则跳过）"""
    from app.models import SalarySurvey

    inserted = 0
    for item in SEED_DATA:
        # 检查是否已存在相同记录
        exists = db.query(SalarySurvey).filter(
            SalarySurvey.job_title == item["job_title"],
            SalarySurvey.platform == item["platform"],
            SalarySurvey.experience_level == item.get("experience_level", "不限"),
            SalarySurvey.salary_min_k == item.get("salary_min_k"),
        ).first()
        if exists:
            continue

        survey = SalarySurvey(
            job_title=item["job_title"],
            platform=item["platform"],
            salary_min_k=item.get("salary_min_k"),
            salary_max_k=item.get("salary_max_k"),
            avg_salary_k=item.get("avg_salary_k"),
            median_salary_k=item.get("median_salary_k"),
            sample_count=item.get("sample_count"),
            city=item.get("city", "全国"),
            experience_level=item.get("experience_level"),
            education_level=item.get("education_level"),
            salary_distribution=item.get("salary_distribution"),
            description=item.get("description"),
            source_url=item.get("source_url"),
        )
        db.add(survey)
        inserted += 1

    db.commit()
    logger.info(f"[薪资采集] 种子数据写入完成，新增{inserted}条")
    return inserted


def get_salary_stats(db, job_title: str = "AI工程师", city: str = None) -> dict:
    """从数据库查询薪资统计数据"""
    from app.models import SalarySurvey
    from sqlalchemy import and_

    filters = [SalarySurvey.job_title == job_title]
    if city:
        filters.append(SalarySurvey.city == city)

    surveys = db.query(SalarySurvey).filter(and_(*filters)).all()

    if not surveys:
        return {"error": f"未找到'{job_title}'的薪资数据"}

    # 找综合数据（不限经验的）
    overall = [s for s in surveys if s.experience_level in ("不限", None)]
    by_exp = {}
    for s in surveys:
        if s.experience_level and s.experience_level != "不限":
            by_exp[s.experience_level] = {
                "salary_k": s.avg_salary_k or s.salary_min_k,
                "platform": s.platform,
            }

    result = {
        "job_title": job_title,
        "data_points": len(surveys),
        "platforms": list(set(s.platform for s in surveys)),
        "by_experience": by_exp,
    }

    if overall:
        s = overall[0]
        result.update({
            "salary_min_k": s.salary_min_k,
            "salary_max_k": s.salary_max_k,
            "salary_range": f"{s.salary_min_k}-{s.salary_max_k}K" if s.salary_min_k and s.salary_max_k else None,
            "sample_count": s.sample_count,
            "salary_distribution": json.loads(s.salary_distribution) if s.salary_distribution else {},
            "description": s.description,
            "source_url": s.source_url,
            "collected_at": s.collected_at.isoformat() if s.collected_at else None,
        })

    return result


def get_all_salary_stats(db) -> list[dict]:
    """获取所有岗位的薪资统计"""
    from app.models import SalarySurvey

    surveys = db.query(SalarySurvey).all()
    job_titles = list(set(s.job_title for s in surveys))

    results = []
    for title in job_titles:
        stats = get_salary_stats(db, title)
        if "error" not in stats:
            results.append(stats)
    return results


async def collect_from_platform(db, platform: str, keywords: list[str] = None) -> dict:
    """通过浏览器采集指定平台的薪资数据（返回采集结果摘要）"""
    platform_info = {
        "jobui": {
            "name": "职友集",
            "method": "browser_mcp",
            "note": "需要浏览器渲染才能绕过验证码",
        },
        "boss": {
            "name": "BOSS直聘",
            "method": "browser_mcp",
            "note": "需要先登录BOSS直聘账号，再访问搜索结果页",
        },
        "liepin": {
            "name": "猎聘",
            "method": "browser_mcp",
            "note": "需要浏览器渲染（客户端渲染）",
        },
        "51job": {
            "name": "51job前程无忧",
            "method": "browser_mcp",
            "note": "需要浏览器渲染",
        },
    }

    if platform not in platform_info:
        return {"error": f"不支持的平台: {platform}"}

    info = platform_info[platform]
    return {
        "platform": platform,
        "name": info["name"],
        "status": "ready",
        "note": info["note"],
        "message": f"请通过浏览器MCP访问{info['name']}网站采集薪资数据",
    }


# ============================================================
# LLM 智能薪资分析
# ============================================================

# 缓存：避免每次请求都调用LLM
_llm_cache = {"result": None, "updated_at": None}
_LLM_CACHE_TTL = 3600  # 缓存1小时


def _collect_all_raw_data(db) -> list[dict]:
    """从数据库收集所有薪资原始数据，格式化为LLM可理解的结构"""
    from app.models import SalarySurvey
    surveys = db.query(SalarySurvey).order_by(SalarySurvey.collected_at.desc()).all()
    records = []
    for s in surveys:
        record = {
            "id": s.id,
            "job_title": s.job_title,
            "platform": s.platform,
            "city": s.city or "全国",
            "experience_level": s.experience_level or "不限",
            "salary_min_k": s.salary_min_k,
            "salary_max_k": s.salary_max_k,
            "avg_salary_k": s.avg_salary_k,
            "sample_count": s.sample_count,
            "description": (s.description or "")[:200],
        }
        records.append(record)
    return records


async def analyze_salary_with_llm(db, force_refresh: bool = False) -> dict:
    """
    使用LLM分析数据库中所有薪资数据，返回按技能层级划分的合理薪资区间。

    返回结构:
    {
      "tiers": {
        "L1": {"salary_min_k": x, "salary_max_k": x, "median_k": x, "analysis": "..."},
        "L2": {...},
        "L3": {...},
        "L4": {...}
      },
      "overall_analysis": "...",
      "data_quality": "high/medium/low",
      "outliers_removed": [...],
      "insights": [...],
      "cached": false,
      "source_count": 25
    }
    """
    import time
    from app.services.llm_client import LLMClient

    # 检查缓存
    now = time.time()
    if (not force_refresh and _llm_cache["result"]
            and _llm_cache["updated_at"]
            and (now - _llm_cache["updated_at"]) < _LLM_CACHE_TTL):
        cached = _llm_cache["result"].copy()
        cached["cached"] = True
        return cached

    # 收集原始数据
    raw_records = _collect_all_raw_data(db)
    if not raw_records:
        return {"error": "数据库中无薪资数据", "tiers": {}}

    # 构建数据摘要（按岗位分组）
    data_summary = {}
    for r in raw_records:
        key = r["job_title"]
        if key not in data_summary:
            data_summary[key] = []
        data_summary[key].append(r)

    # 格式化给LLM的数据文本
    data_text_lines = []
    for job_title, records in data_summary.items():
        data_text_lines.append(f"\n### {job_title}（{len(records)}条记录）")
        for r in records:
            salary_info = ""
            if r["salary_min_k"] and r["salary_max_k"]:
                salary_info = f"薪资范围: {r['salary_min_k']}-{r['salary_max_k']}K/月"
            if r["avg_salary_k"]:
                salary_info += f"，平均: {r['avg_salary_k']}K/月"
            exp_info = f"，经验: {r['experience_level']}" if r["experience_level"] != "不限" else ""
            city_info = f"，城市: {r['city']}" if r["city"] != "全国" else ""
            sample_info = f"，样本: {r['sample_count']}" if r["sample_count"] else ""
            platform_info = f"[来源: {r['platform']}]"
            desc = f" - {r['description'][:80]}" if r["description"] else ""
            data_text_lines.append(
                f"  {platform_info} {salary_info}{exp_info}{city_info}{sample_info}{desc}"
            )
    data_text = "\n".join(data_text_lines)

    # 调用LLM
    llm = LLMClient(db)
    result = await llm.call_llm_json(
        prompt=f"""你是一位资深人力资源分析师和AI行业薪酬专家。

以下是从多个招聘平台采集到的AI相关岗位薪资数据（共{len(raw_records)}条记录）：

{data_text}

请对这些数据进行专业分析，按照AI工程师的技能层级（L1-L4）给出合理的薪资区间判断。

**技能层级定义：**
- L1（基础）：掌握Python、基础算法，对应初级AI工程师/AI应用开发者，经验0-2年
- L2（中级）：掌握机器学习框架(PyTorch/TensorFlow)、RAG/Agent开发，对应中级AI工程师，经验2-4年
- L3（高级）：掌握系统设计、模型调优、MLOps，对应高级AI工程师/架构师，经验4-7年
- L4（专家）：掌握大模型训练、前沿算法研究、多模态，对应AI技术专家/研究员，经验7年以上

**分析要求：**
1. 识别并排除明显不合理的极端数据（如把全部经验混在一起的6K-50K范围太宽泛，应结合经验级别细分）
2. 区分不同经验级别的薪资差异
3. 考虑数据来源可信度（职友集样本量大较可靠，BOSS直聘/猎聘反映最新市场，51job侧重传统招聘）
4. 当前时间2025-2026年，AI行业薪资趋势

请按以下JSON格式输出：
{{
  "tiers": {{
    "L1": {{
      "salary_min_k": 合理最低月薪(千),
      "salary_max_k": 合理最高月薪(千),
      "median_k": 中位数月薪(千),
      "job_titles": "对应的典型岗位名称",
      "analysis": "分析说明（基于哪些数据得出此结论，1-2句话）"
    }},
    "L2": {{ "salary_min_k": ..., "salary_max_k": ..., "median_k": ..., "job_titles": "...", "analysis": "..." }},
    "L3": {{ "salary_min_k": ..., "salary_max_k": ..., "median_k": ..., "job_titles": "...", "analysis": "..." }},
    "L4": {{ "salary_min_k": ..., "salary_max_k": ..., "median_k": ..., "job_titles": "...", "analysis": "..." }}
  }},
  "overall_analysis": "整体市场薪资趋势总结（2-3句话）",
  "data_quality": "high 或 medium 或 low（对当前数据质量的评估）",
  "outliers_removed": ["被排除的不合理数据说明"],
  "insights": ["关键洞察1", "关键洞察2", "关键洞察3"]
}}

注意：薪资单位为K/月（千元/月），请给出合理的区间，不要简单取原始数据的最小/最大值。""",
        system_prompt="你是一位专业的人力资源薪酬分析师，擅长从多源数据中提取合理的薪资区间。请用数据说话，排除异常值。",
        purpose="salary_analysis",
    )

    # 缓存结果
    if "error" not in result:
        result["source_count"] = len(raw_records)
        result["cached"] = False
        _llm_cache["result"] = result
        _llm_cache["updated_at"] = now
        logger.info(f"[LLM薪资分析] 分析完成，数据量: {len(raw_records)}条")

    return result
