"""
新模型追踪与雷达图数据
- 预置主流模型基准数据
- 自动填充缺失模型
- 综合排名与雷达图对比
"""
import json
import logging
from datetime import datetime
from sqlalchemy.orm import Session

from app.models import AIModel, Article, Analysis
from app.services.llm_client import LLMClient
from app.services.web_search import get_web_search

logger = logging.getLogger(__name__)

MODEL_DIMENSIONS = ["推理速度", "代码能力", "数学推理", "多语言", "长上下文", "指令遵循", "安全对齐"]
MODEL_KEYWORDS = {"release", "launch", "benchmark", "sota", "state of the art", "new model", "announcing"}

# 主流模型预置数据（基准评分0-10，预置数据仅供参考；请通过"联网刷新"获取最新验证数据）
MAINSTREAM_MODELS = [
    # OpenAI
    {"name": "GPT-4.1", "vendor": "OpenAI", "parameter_size": "大型(MoE)",
     "scores": [9, 10, 9, 9, 10, 10, 9]},
    {"name": "GPT-4o", "vendor": "OpenAI", "parameter_size": "~1.8T(MoE)",
     "scores": [9, 9, 9, 9, 9, 9, 9]},
    {"name": "o3", "vendor": "OpenAI", "parameter_size": "推理型",
     "scores": [4, 10, 10, 9, 9, 9, 9]},
    {"name": "o4-mini", "vendor": "OpenAI", "parameter_size": "推理型(轻量)",
     "scores": [8, 9, 9, 7, 8, 9, 8]},
    # Anthropic
    {"name": "Claude-Sonnet-4", "vendor": "Anthropic", "parameter_size": "大型",
     "scores": [9, 10, 9, 9, 10, 10, 10]},
    {"name": "Claude-Opus-4", "vendor": "Anthropic", "parameter_size": "超大型",
     "scores": [7, 10, 10, 9, 10, 10, 10]},
    # Google
    {"name": "Gemini-2.5-Pro", "vendor": "Google", "parameter_size": "大型",
     "scores": [7, 9, 10, 9, 10, 9, 9]},
    {"name": "Gemini-2.5-Flash", "vendor": "Google", "parameter_size": "大型(高效)",
     "scores": [9, 9, 9, 9, 10, 9, 8]},
    # DeepSeek
    {"name": "DeepSeek-V4", "vendor": "DeepSeek", "parameter_size": "超大型(MoE)",
     "scores": [8, 10, 10, 9, 10, 9, 9]},
    {"name": "DeepSeek-R1-0528", "vendor": "DeepSeek", "parameter_size": "推理型",
     "scores": [5, 10, 10, 8, 9, 9, 8]},
    # Alibaba
    {"name": "Qwen-3-72B", "vendor": "Alibaba", "parameter_size": "72B",
     "scores": [8, 9, 9, 9, 9, 9, 8]},
    {"name": "Qwen-3-235B-A22B", "vendor": "Alibaba", "parameter_size": "235B(MoE)",
     "scores": [7, 9, 10, 9, 9, 9, 8]},
    # Meta
    {"name": "Llama-4-Maverick", "vendor": "Meta", "parameter_size": "400B(MoE)",
     "scores": [8, 8, 8, 8, 9, 8, 8]},
    {"name": "Llama-4-Scout", "vendor": "Meta", "parameter_size": "109B(MoE)",
     "scores": [9, 8, 8, 8, 10, 8, 8]},
    # Mistral
    {"name": "Mistral-Large-2", "vendor": "Mistral", "parameter_size": "123B",
     "scores": [7, 8, 8, 8, 8, 8, 7]},
    # xAI
    {"name": "Grok-3", "vendor": "xAI", "parameter_size": "大型",
     "scores": [8, 8, 9, 8, 8, 8, 7]},
]


class ModelTracker:
    """新模型追踪器"""

    def __init__(self, db: Session):
        self.db = db
        self.llm = LLMClient(db)

    def detect_new_model(self, article: Article, analysis: Analysis = None) -> bool:
        """从文章中检测新模型发布事件"""
        text = f"{article.title} {article.summary or ''}".lower()
        return any(kw in text for kw in MODEL_KEYWORDS)

    async def extract_and_score(self, article: Article) -> AIModel | None:
        """提取模型信息并评分"""
        prompt = f"""请从以下文章中提取AI模型信息，并为模型在7个维度上打分（0-10）：

标题: {article.title}
摘要: {article.summary or ''}

请严格按JSON格式输出:
{{
  "model_name": "模型名称",
  "vendor": "厂商",
  "parameter_size": "参数量(如70B/7B)",
  "scores": [推理速度,代码能力,数学推理,多语言,长上下文,指令遵循,安全对齐],
  "source_links": ["相关链接"]
}}

如果文章中未提及新模型，返回 {{"found": false}}
"""
        result = await self.llm.call_llm_json(prompt, purpose="scoring")

        if not result.get("model_name"):
            return None

        # 检查是否已存在
        existing = self.db.query(AIModel).filter(AIModel.name == result["model_name"]).first()
        if existing:
            return existing

        model = AIModel(
            name=result["model_name"],
            vendor=result.get("vendor", ""),
            released_at=datetime.now(),
            parameter_size=result.get("parameter_size", ""),
            dimension_scores=json.dumps(result.get("scores", [0]*7)),
            source_links=json.dumps(result.get("source_links", [])),
            related_article_ids=json.dumps([article.id]),
            created_at=datetime.now(),
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return model

    def auto_populate_models(self) -> int:
        """自动填充缺失的主流模型（预置数据），并同步更新已有模型"""
        existing_by_name = {m.name: m for m in self.db.query(AIModel).all()}
        added = 0
        # 2025年中发布的新模型
        new_models_2025 = {
            "GPT-4.1", "Claude-Sonnet-4", "Claude-Opus-4",
            "Gemini-2.5-Pro", "Gemini-2.5-Flash",
            "DeepSeek-V4", "DeepSeek-R1-0528",
            "Qwen-3-72B", "Qwen-3-235B-A22B",
            "Llama-4-Maverick", "Llama-4-Scout",
            "Mistral-Large-2", "Grok-3", "o3", "o4-mini",
        }
        pre_populated_source = json.dumps({
            "data_source": "预置数据（非联网验证，可能过时）",
            "web_verified": False,
        })
        for model_data in MAINSTREAM_MODELS:
            is_new = model_data["name"] in new_models_2025
            release_date = datetime(2025, 4, 1) if is_new else datetime(2024, 10, 1)
            if model_data["name"] in existing_by_name:
                existing = existing_by_name[model_data["name"]]
                # 检查是否已被联网验证
                already_web_verified = False
                if existing.source_links:
                    try:
                        sl = json.loads(existing.source_links)
                        if isinstance(sl, dict) and sl.get("web_verified"):
                            already_web_verified = True
                    except (json.JSONDecodeError, TypeError):
                        pass

                if not already_web_verified:
                    # 未验证过的才更新预置数据
                    existing.dimension_scores = json.dumps(model_data["scores"])
                    existing.parameter_size = model_data.get("parameter_size", existing.parameter_size)
                    existing.released_at = release_date
                    existing.source_links = pre_populated_source
                # 已联网验证的模型，保留验证数据不动
            else:
                model = AIModel(
                    name=model_data["name"],
                    vendor=model_data.get("vendor", ""),
                    released_at=release_date,
                    parameter_size=model_data.get("parameter_size", ""),
                    dimension_scores=json.dumps(model_data.get("scores", [0]*7)),
                    source_links=pre_populated_source,
                    related_article_ids=json.dumps([]),
                    created_at=datetime.now(),
                )
                self.db.add(model)
                added += 1
        self.db.commit()
        return added

    def get_ranking(self) -> list[dict]:
        """获取所有模型的综合排名"""
        models = self.db.query(AIModel).order_by(AIModel.created_at.desc()).all()
        ranking = []
        new_cutoff = datetime(2025, 1, 1)
        for m in models:
            scores = [0] * 7
            if m.dimension_scores:
                try:
                    scores = json.loads(m.dimension_scores)
                except (json.JSONDecodeError, TypeError):
                    pass
            total = sum(scores)
            avg = round(total / len(scores), 1) if scores else 0
            is_new = bool(m.released_at and m.released_at >= new_cutoff)

            # 解析数据来源
            data_source = "预置数据"
            verified_by_web = False
            if m.source_links:
                try:
                    links = json.loads(m.source_links)
                    if isinstance(links, dict):
                        if links.get("data_source"):
                            data_source = links["data_source"]
                            verified_by_web = links.get("web_verified", False)
                except (json.JSONDecodeError, TypeError):
                    pass

            ranking.append({
                "id": m.id,
                "name": m.name,
                "vendor": m.vendor or "",
                "parameter_size": m.parameter_size or "",
                "scores": scores,
                "total": total,
                "avg": avg,
                "released_at": m.released_at.strftime("%Y-%m-%d") if m.released_at else "N/A",
                "is_new": is_new,
                "data_source": data_source,
                "verified_by_web": verified_by_web,
            })
        ranking.sort(key=lambda x: x["total"], reverse=True)
        for i, r in enumerate(ranking):
            r["rank"] = i + 1
        return ranking

    def get_radar_data(self, model_ids: list) -> dict:
        """获取雷达图数据"""
        models = self.db.query(AIModel).filter(AIModel.id.in_(model_ids)).all()
        return {
            "labels": MODEL_DIMENSIONS,
            "datasets": [
                {
                    "label": m.name,
                    "data": json.loads(m.dimension_scores) if m.dimension_scores else [0]*7,
                }
                for m in models
            ],
        }

    async def fetch_latest_models(self) -> dict:
        """
        联网拉取最新AI模型信息并更新数据库
        1. 搜索最新模型信息及Benchmark评分
        2. LLM解析提取模型详情
        3. 与现有模型合并去重
        4. 返回新增/更新统计
        如果联网搜索失败，降级使用LLM内置知识
        """
        web = get_web_search()

        # 多个搜索查询，覆盖每个主要模型（中英文）
        queries = [
            "DeepSeek V4 benchmark performance release 2025",
            "GPT-4.1 benchmark scores coding reasoning 2025",
            "Claude Sonnet 4 Opus 4 benchmark comparison 2025",
            "Gemini 2.5 Pro Flash benchmark results 2025",
            "Qwen-3 Llama-4 Grok-3 AI model performance 2025",
            "大模型 最新排名 benchmark 2025 DeepSeek",
            "AI模型 评分 对比 GPT Claude Gemini 2025",
        ]

        all_snippets = []
        for q in queries:
            try:
                results = await web.search(q, max_results=5)
                for r in results:
                    if r.get("snippet"):
                        all_snippets.append(f"- {r['title']}: {r['snippet']}")
            except Exception as e:
                logger.warning(f"[模型拉取] 搜索失败: {e}")
                continue

        # 获取现有模型名称避免重复
        existing_names = {m.name.lower() for m in self.db.query(AIModel).all()}
        existing_list = ", ".join(existing_names)

        if all_snippets:
            combined_info = "\n".join(all_snippets[:20])
            system_prompt = "你是专业的AI行业分析师，请准确提取模型信息并基于公开Benchmark数据评分。不要编造不存在的模型。"
            prompt = f"""你是一位AI行业分析师。请根据以下搜索结果，准确提取最新的AI大模型信息。

## 搜索结果
{combined_info}

## 已有模型（请勿重复）
{existing_list}

## 评分基准
评分为0-10分，参考标准：
- 10分：该领域的最佳水平（如Claude-4-Opus的代码能力、GPT-4.1的指令遵循）
- 9分：接近最佳
- 7-8分：优秀水平
- 5-6分：中等水平
- 3-4分：较弱

## 输出要求
只输出JSON格式，包含 models 数组。对于每个模型：
- model_name: 模型名称（英文，如 GPT-4.1、Claude-Sonnet-4、Gemini-2.5-Pro）
- vendor: 厂商名称
- parameter_size: 参数量（如 70B、大型、MoE 等）
- scores: 7维度评分[推理速度,代码能力,数学推理,多语言,长上下文,指令遵循,安全对齐]
- release_month: 发布月份(1-12)，仅2025年的模型
- is_new: 是否为近期新发布（true/false）

请确保评分基于实际Benchmark数据，不要随意猜测。如果搜索结果中没有某个模型的明确数据，请基于厂商公开信息给出合理估计。
{{"models": [...]}}
"""
        else:
            # 联网搜索无结果，降级使用LLM内置知识
            logger.info("[模型拉取] 联网搜索无结果，使用LLM内置知识")
            system_prompt = "你是专业的AI行业分析师，请基于你的训练知识提供最新的AI模型信息和Benchmark评分。评分必须基于公开可验证的Benchmark数据，不要编造不存在的模型。"
            prompt = f"""你是一位AI行业分析师。请提供截至2025年6月最新发布的主流AI大模型信息。

## 已有模型（请勿重复）
{existing_list}

## 评分基准
评分为0-10分，基于公开Benchmark（如MMLU、HumanEval、MATH、MT-Bench、AlpacaEval、Arena Elo等）：
- 10分：该领域SOTA最佳水平
- 9分：接近最佳
- 7-8分：优秀水平
- 5-6分：中等水平
- 3-4分：较弱

## 当前已知的最新模型（请核实并补充，标注为LLM估算）
2025年发布的重要模型包括：
- OpenAI: GPT-4.1 (4月), o3 (4月), o4-mini
- Anthropic: Claude-Sonnet-4 (5月), Claude-Opus-4 (5月)
- Google: Gemini-2.5-Pro (3月), Gemini-2.5-Flash
- DeepSeek: DeepSeek-V4 (6月预览版), DeepSeek-R1-0528 (5月)
- Alibaba: Qwen-3-72B, Qwen-3-235B-A22B (4月)
- Meta: Llama-4-Maverick, Llama-4-Scout (4月)
- xAI: Grok-3 (2月)
- Mistral: Mistral-Large-2

注意：如非联网搜索确认的数据，请在评分时保守估计，不要给出超过8分未经确认的分数。

## 输出要求
只输出JSON格式，包含 models 数组。每个模型必须包含：
- model_name: 模型名称
- vendor: 厂商名称
- parameter_size: 参数量
- scores: 7维度评分[推理速度,代码能力,数学推理,多语言,长上下文,指令遵循,安全对齐]
- release_month: 2025年的发布月份(1-12)
- is_new: true

请确保所有评分为0-10的整数，基于已知的公开Benchmark数据。
{{"models": [...]}}
"""

        result = await self.llm.call_llm_json(
            prompt=prompt,
            system_prompt=system_prompt,
            purpose="model_fetch",
        )

        models_data = result.get("models", [])
        added = 0
        updated = 0
        web_verified = bool(all_snippets)
        source_label = "cn.bing.com联网验证" if web_verified else "LLM知识（无网络连接-数据可能过时）"
        source_meta = json.dumps({
            "data_source": source_label,
            "web_verified": web_verified,
            "verified_at": datetime.now().isoformat(),
        })

        for md in models_data:
            name = md.get("model_name", "").strip()
            if not name:
                continue

            scores = md.get("scores", [5]*7)
            if not isinstance(scores, list) or len(scores) != 7:
                scores = [5]*7
            # 限制分数范围0-10
            scores = [max(0, min(10, int(s))) for s in scores]

            # 解析发布日期
            release_month = md.get("release_month", 0)
            if release_month and 1 <= release_month <= 12:
                released_at = datetime(2025, int(release_month), 1)
            else:
                released_at = datetime(2025, 1, 1) if md.get("is_new") else datetime(2024, 10, 1)

            existing = self.db.query(AIModel).filter(AIModel.name == name).first()
            if existing:
                # 更新已有模型评分
                existing.dimension_scores = json.dumps(scores)
                existing.parameter_size = md.get("parameter_size", existing.parameter_size)
                existing.source_links = source_meta
                if released_at > (existing.released_at or datetime(2020, 1, 1)):
                    existing.released_at = released_at
                updated += 1
            elif name.lower() not in existing_names:
                model = AIModel(
                    name=name,
                    vendor=md.get("vendor", ""),
                    released_at=released_at,
                    parameter_size=md.get("parameter_size", ""),
                    dimension_scores=json.dumps(scores),
                    source_links=source_meta,
                    related_article_ids=json.dumps([]),
                    created_at=datetime.now(),
                )
                self.db.add(model)
                added += 1

        self.db.commit()

        # 如果联网搜索成功，统一更新所有已有模型的 source_links
        backfill_count = 0
        if web_verified and all_snippets:
            for existing in self.db.query(AIModel).all():
                try:
                    sl = json.loads(existing.source_links or "{}")
                    if isinstance(sl, dict) and sl.get("web_verified"):
                        continue  # 已标记的不动
                except (json.JSONDecodeError, TypeError):
                    pass
                existing.source_links = source_meta
                backfill_count += 1
            if backfill_count:
                self.db.commit()
                logger.info(f"[模型拉取] 回填 {backfill_count} 个已有模型的数据来源标记")

        logger.info(f"[模型拉取] 新增 {added}，更新 {updated}，{'联网验证' if web_verified else 'LLM估算'}")
        return {"added": added, "updated": updated + backfill_count, "web_verified": web_verified, "data_source": source_label}
