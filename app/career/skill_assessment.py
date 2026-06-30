"""
技能评估与市场需求对比服务
功能：
1. 列出当前市场核心主流技术
2. LLM生成评估题目（判断用户在某技术的掌握水平）
3. 给出市场对比评价（高于/满足/不满足市场需求）
4. 若不满足，给出学习路径及ROI推荐
"""
import json
import logging
from typing import Optional

from sqlalchemy.orm import Session

from app.models import UserSkill, JobDescription
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)

# 当前AI领域核心主流技术（含市场热度、职业等级分类和薪资影响）
# tier 分级体系（基于职业发展路径）：
#   L1 必会技能 - 入行基础，必须掌握才能胜任AI岗位
#   L2 薪资增长 - 掌握后能带来显著薪资增长（约30%-80%提升）
#   L3 拓展技能 - 拓展职业广度和深度，增强竞争力
#   L4 热门新技术 - 行业前沿新兴技术，掌握后可抢占先机
# learning_hours: 达到熟练水平（proficiency=4）的预估学习小时数
# salary_boost_pct: 掌握该技能后预估的平均薪资提升百分比
# irreplaceability: 技能不可替代性（1-10分，分数越高越不可被自动化替代）
CORE_TECHNOLOGIES = [
    # ============================================================
    # L1 必会技能（入行基础）
    # ============================================================
    {"name": "Python", "category": "工程", "demand": "高", "tier": 1, "tier_name": "L1-必会",
     "learning_hours": 80, "salary_boost_pct": 10, "irreplaceability": 3,
     "description": "Python编程、异步编程、类型注解、数据处理"},
    {"name": "LLM基础原理", "category": "LLM基础", "demand": "高", "tier": 1, "tier_name": "L1-必会",
     "learning_hours": 60, "salary_boost_pct": 15, "irreplaceability": 7,
     "description": "Transformer架构、注意力机制、Tokenization等"},
    {"name": "Prompt Engineering", "category": "LLM基础", "demand": "高", "tier": 1, "tier_name": "L1-必会",
     "learning_hours": 30, "salary_boost_pct": 10, "irreplaceability": 4,
     "description": "提示词工程、CoT、Few-shot、系统提示词设计"},
    {"name": "FastAPI", "category": "工程", "demand": "中", "tier": 1, "tier_name": "L1-必会",
     "learning_hours": 40, "salary_boost_pct": 8, "irreplaceability": 2,
     "description": "Web API开发、异步框架、依赖注入"},
    {"name": "Ollama本地部署", "category": "LLM基础", "demand": "中", "tier": 1, "tier_name": "L1-必会",
     "learning_hours": 10, "salary_boost_pct": 5, "irreplaceability": 2,
     "description": "本地LLM运行、模型管理、私有化部署方案"},
    {"name": "Dify/Coze低代码平台", "category": "应用", "demand": "中", "tier": 1, "tier_name": "L1-必会",
     "learning_hours": 20, "salary_boost_pct": 8, "irreplaceability": 1,
     "description": "AI应用低代码构建、工作流编排、知识库管理"},
    {"name": "Cursor/Copilot工具", "category": "应用", "demand": "高", "tier": 1, "tier_name": "L1-必会",
     "learning_hours": 15, "salary_boost_pct": 5, "irreplaceability": 1,
     "description": "AI编程助手使用、代码补全、智能重构"},

    # ============================================================
    # L2 薪资增长技能（显著提升薪资）
    # ============================================================
    {"name": "RAG架构", "category": "RAG", "demand": "高", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 100, "salary_boost_pct": 30, "irreplaceability": 7,
     "description": "检索增强生成、文档切分、向量检索、重排序"},
    {"name": "AI Agent框架", "category": "Agent", "demand": "高", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 120, "salary_boost_pct": 35, "irreplaceability": 8,
     "description": "LangChain/LangGraph/CrewAI等Agent开发框架"},
    {"name": "模型微调(Fine-tuning)", "category": "LLM基础", "demand": "高", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 150, "salary_boost_pct": 40, "irreplaceability": 8,
     "description": "LoRA/QLoRA/全量微调、数据准备、训练策略"},
    {"name": "Function Calling", "category": "Agent", "demand": "高", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 60, "salary_boost_pct": 20, "irreplaceability": 5,
     "description": "工具调用、API集成、结构化输出"},
    {"name": "向量数据库", "category": "RAG", "demand": "高", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 50, "salary_boost_pct": 15, "irreplaceability": 4,
     "description": "Milvus/Chroma/Weaviate/Pinecone等向量存储"},
    {"name": "DeepSeek系列", "category": "LLM基础", "demand": "高", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 40, "salary_boost_pct": 15, "irreplaceability": 4,
     "description": "DeepSeek-R1/V3模型架构、MoE、开源LLM应用"},
    {"name": "Embedding模型", "category": "RAG", "demand": "中", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 40, "salary_boost_pct": 12, "irreplaceability": 4,
     "description": "文本向量化、多模态Embedding、模型选型"},
    {"name": "LlamaIndex", "category": "RAG", "demand": "中", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 60, "salary_boost_pct": 15, "irreplaceability": 4,
     "description": "数据索引框架、数据连接器、查询引擎"},
    {"name": "代码生成", "category": "前沿", "demand": "高", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 80, "salary_boost_pct": 20, "irreplaceability": 5,
     "description": "代码LLM、Cursor/Copilot类工具开发"},
    {"name": "Docker/K8s", "category": "工程", "demand": "中", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 100, "salary_boost_pct": 18, "irreplaceability": 4,
     "description": "容器化部署、编排管理、GPU容器"},
    {"name": "MCP协议", "category": "Agent", "demand": "中", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 30, "salary_boost_pct": 15, "irreplaceability": 5,
     "description": "Model Context Protocol、工具发现与连接"},
    {"name": "LLM评估(Evaluation)", "category": "评估", "demand": "高", "tier": 2, "tier_name": "L2-薪资增长",
     "learning_hours": 60, "salary_boost_pct": 15, "irreplaceability": 5,
     "description": "自动评估、人工评估、基准测试、A/B测试"},

    # ============================================================
    # L3 拓展技能（拓展职业边界）
    # ============================================================
    {"name": "模型量化与部署", "category": "LLM基础", "demand": "中", "tier": 3, "tier_name": "L3-拓展",
     "learning_hours": 120, "salary_boost_pct": 25, "irreplaceability": 7,
     "description": "GPTQ/AWQ/GGUF量化、vLLM/TGI推理部署"},
    {"name": "LLM可观测性", "category": "评估", "demand": "中", "tier": 3, "tier_name": "L3-拓展",
     "learning_hours": 80, "salary_boost_pct": 15, "irreplaceability": 5,
     "description": "Langfuse/Phoenix、链路追踪、成本监控"},
    {"name": "OpenAI Assistants API", "category": "Agent", "demand": "中", "tier": 3, "tier_name": "L3-拓展",
     "learning_hours": 40, "salary_boost_pct": 12, "irreplaceability": 3,
     "description": "Assistants/Threads/Runs API、文件搜索、代码解释器"},
    {"name": "ComfyUI", "category": "应用", "demand": "中", "tier": 3, "tier_name": "L3-拓展",
     "learning_hours": 60, "salary_boost_pct": 10, "irreplaceability": 3,
     "description": "图像生成工作流、节点编辑、模型加载"},

    # ============================================================
    # L4 热门新技术（抢占未来赛道）
    # ============================================================
    {"name": "多Agent协作", "category": "Agent", "demand": "中", "tier": 4, "tier_name": "L4-热门新",
     "learning_hours": 200, "salary_boost_pct": 30, "irreplaceability": 9,
     "description": "多Agent编排、任务分解、通信协议"},
    {"name": "多模态模型", "category": "前沿", "demand": "中", "tier": 4, "tier_name": "L4-热门新",
     "learning_hours": 180, "salary_boost_pct": 35, "irreplaceability": 8,
     "description": "视觉-语言模型、语音模型、图像生成"},
    {"name": "RLHF/DPO对齐", "category": "前沿", "demand": "中", "tier": 4, "tier_name": "L4-热门新",
     "learning_hours": 250, "salary_boost_pct": 40, "irreplaceability": 9,
     "description": "人类偏好对齐、奖励模型、安全对齐"},
    {"name": "OpenClaw机器人", "category": "前沿", "demand": "中", "tier": 4, "tier_name": "L4-热门新",
     "learning_hours": 300, "salary_boost_pct": 50, "irreplaceability": 10,
     "description": "具身智能、机器人操控、视觉-语言-动作模型"},
    {"name": "GPU/CUDA编程", "category": "工程", "demand": "中", "tier": 4, "tier_name": "L4-热门新",
     "learning_hours": 200, "salary_boost_pct": 30, "irreplaceability": 9,
     "description": "GPU计算、CUDA优化、显存管理"},
]


class SkillAssessmentService:
    """技能评估服务"""

    def __init__(self, db: Session):
        self.db = db
        self.llm = LLMClient(db)

    def get_core_technologies(self) -> list[dict]:
        """返回市场核心主流技术列表（含市场需求等级）"""
        # 补充用户已有的技能标记
        user_skills = {s.name: s for s in self.db.query(UserSkill).all()}
        result = []
        for tech in CORE_TECHNOLOGIES:
            item = dict(tech)
            skill = user_skills.get(tech["name"])
            if skill:
                item["user_proficiency"] = skill.proficiency
                item["user_has"] = True
            else:
                item["user_proficiency"] = 0
                item["user_has"] = False
            result.append(item)
        return result

    async def generate_assessment(self, tech_name: str) -> dict:
        """为指定技术生成评估题目（3-5道）"""
        # 查找技术详情
        tech_info = next((t for t in CORE_TECHNOLOGIES if t["name"] == tech_name), None)
        if not tech_info:
            tech_info = {"name": tech_name, "category": "其他", "demand": "中", "description": tech_name}

        prompt = f"""你是一位资深AI技术面试官。请针对技术「{tech_name}」设计5道评估题，用于判断工程师在该技术上的掌握水平。

技术要求：{tech_info['description']}

请设计以下难度的题目：
- 2道基础概念题（考察是否了解基本原理）
- 2道实践应用题（考察是否有实际使用经验）
- 1道进阶/架构题（考察深度理解和系统设计能力）

每道题为选择题，4个选项（A/B/C/D），其中只有一个是最佳答案。

请严格按以下JSON格式输出：
{{
  "tech_name": "{tech_name}",
  "questions": [
    {{
      "id": 1,
      "difficulty": "基础",
      "question": "题目内容",
      "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
      "answer": "A",
      "explanation": "解析说明"
    }}
  ]
}}
"""
        result = await self.llm.call_llm_json(
            prompt=prompt,
            system_prompt="你是一位专业的AI技术评估专家，请严格按照JSON格式输出。",
            purpose="assessment",
        )
        return result

    async def evaluate_answers(self, tech_name: str, answers: list[dict], questions: list[dict] = None) -> dict:
        """
        评估用户答题结果，给出市场对比评价

        answers: [{"id": 1, "selected": "A"}, ...]
        questions: 原始题目列表（从generate_assessment返回的，含正确答案）
        返回：评分、市场对比、学习建议
        """
        # 使用前端传回的原始题目（含正确答案），避免重新生成导致不匹配
        if not questions:
            return {"error": "缺少题目数据，请重新生成评估"}

        # 2. 计算得分
        correct = 0
        details = []
        for q in questions:
            user_answer = next(
                (a["selected"] for a in answers if a.get("id") == q.get("id")),
                ""
            )
            is_correct = user_answer.upper().strip() == q.get("answer", "").upper().strip()
            if is_correct:
                correct += 1
            details.append({
                "id": q.get("id"),
                "difficulty": q.get("difficulty"),
                "question": q.get("question", "")[:80],
                "correct": is_correct,
                "user_answer": user_answer,
                "correct_answer": q.get("answer"),
                "explanation": q.get("explanation"),
            })

        total = len(questions)
        score_pct = round(correct / total * 100, 1)

        # 3. 判断掌握水平（1-5）
        if score_pct >= 90:
            proficiency = 5
            level = "精通"
        elif score_pct >= 70:
            proficiency = 4
            level = "熟练"
        elif score_pct >= 50:
            proficiency = 3
            level = "掌握"
        elif score_pct >= 30:
            proficiency = 2
            level = "了解"
        else:
            proficiency = 1
            level = "入门"

        # 4. 市场对比评价
        tech_info = next((t for t in CORE_TECHNOLOGIES if t["name"] == tech_name), None)
        demand = tech_info["demand"] if tech_info else "中"

        # 市场需求对应的最低熟练度
        demand_threshold = {"高": 4, "中": 3, "低": 2}
        required_proficiency = demand_threshold.get(demand, 3)

        if proficiency > required_proficiency:
            market_eval = "高于市场需求"
            eval_color = "green"
            eval_icon = "🌟"
        elif proficiency >= required_proficiency:
            market_eval = "满足市场需求"
            eval_color = "blue"
            eval_icon = "✅"
        else:
            market_eval = "不满足市场需求"
            eval_color = "red"
            eval_icon = "⚠️"

        # 5. 更新用户技能
        from app.career.skill_profile import SkillProfileService
        svc = SkillProfileService(self.db)
        category = tech_info["category"] if tech_info else "其他"
        svc.manual_update_skill(name=tech_name, proficiency=proficiency, category=category)

        # 6. 如果不满足市场需求，生成学习路径
        learning_path = None
        if proficiency < required_proficiency:
            learning_path = await self._generate_learning_path(
                tech_name, proficiency, required_proficiency, tech_info
            )

        return {
            "tech_name": tech_name,
            "score": correct,
            "total": total,
            "score_pct": score_pct,
            "proficiency": proficiency,
            "level": level,
            "market_demand": demand,
            "market_eval": market_eval,
            "eval_color": eval_color,
            "eval_icon": eval_icon,
            "details": details,
            "learning_path": learning_path,
        }

    async def _generate_learning_path(
        self, tech_name: str, current_level: int, required_level: int, tech_info: Optional[dict]
    ) -> dict:
        """为不满足市场需求的技术生成学习路径和ROI"""
        # 利用已有的LearningPathRecommender计算ROI
        from app.career.learning_path import LearningPathRecommender
        recommender = LearningPathRecommender(self.db)
        roi_data = recommender.calculate_roi(tech_name)

        level_names = {1: "入门", 2: "了解", 3: "掌握", 4: "熟练", 5: "精通"}

        prompt = f"""你是一位AI技术学习规划师。用户正在学习「{tech_name}」，当前水平为「{level_names.get(current_level, '入门')}」，
需要达到「{level_names.get(required_level, '熟练')}」水平以满足市场需求。

技术描述：{tech_info['description'] if tech_info else tech_name}

请给出一份具体的学习路径规划，严格按JSON格式输出：
{{
  "current_level": "{level_names.get(current_level, '入门')}",
  "target_level": "{level_names.get(required_level, '熟练')}",
  "estimated_weeks": 预估周数,
  "learning_steps": [
    {{
      "phase": "阶段名称",
      "duration": "预估时间",
      "tasks": ["具体学习任务1", "具体学习任务2"],
      "resources": ["推荐学习资源（书籍/课程/文档）"]
    }}
  ],
  "practice_projects": ["实战项目建议1", "实战项目建议2"],
  "tips": "学习建议（2-3句话）"
}}
"""
        path = await self.llm.call_llm_json(
            prompt=prompt,
            system_prompt="你是一位专业的AI技术学习规划师，请输出实用的学习路径建议。",
            purpose="learning_path",
        )

        # 附加ROI数据
        path["roi"] = roi_data
        return path
