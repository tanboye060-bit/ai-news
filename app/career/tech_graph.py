"""
技术关联图谱构建
从文章内容+分析结果中自动提取技术关联关系
使用networkx进行图计算，前端使用vis.js/d3.js可视化
"""
import json
import logging
from collections import Counter
from typing import Optional

from sqlalchemy.orm import Session

from app.models import TechRelation, Analysis, Article
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)

# 预定义的技术节点（可扩展）
KNOWN_TECHS = [
    "RAG", "LangChain", "LlamaIndex", "向量数据库", "Elasticsearch",
    "Transformer", "BERT", "GPT", "LLaMA", "Qwen", "Mistral",
    "LoRA", "QLoRA", "RLHF", "DPO", "Fine-tuning",
    "vLLM", "TensorRT", "ONNX", "量化", "KV Cache",
    "Agent", "Tool Calling", "MCP", "Function Calling",
    "Prompt Engineering", "Chain of Thought", "ReAct",
    "Stable Diffusion", "DALL-E", "ComfyUI",
    "LangFuse", "Phoenix", "W&B", "MLflow",
    "FastAPI", "Docker", "Kubernetes", "Redis", "PostgreSQL",
    "PyTorch", "TensorFlow", "CUDA",
    "知识图谱", "Neo4j", "多模态", "语音识别", "TTS",
]


class TechGraphService:
    """技术关联图谱服务"""

    def __init__(self, db: Session):
        self.db = db
        self.llm = LLMClient(db)

    def build_tech_graph(self) -> int:
        """
        从文章内容+分析结果中自动提取技术关联关系：
        1. 共现分析：同一篇文章中同时出现的技术对
        2. LLM辅助判断关系类型（依赖/互补/替代/前置）
        """
        analyses = self.db.query(Analysis).all()
        if not analyses:
            return 0

        # 1. 共现分析
        co_occurrence: Counter = Counter()
        for analysis in analyses:
            # 从分析内容中提取技术关键词
            text_parts = []
            if analysis.core_solution:
                text_parts.append(analysis.core_solution)
            if analysis.matched_pain_points:
                text_parts.append(analysis.matched_pain_points)
            if analysis.expected_benefit:
                text_parts.append(analysis.expected_benefit)

            full_text = " ".join(text_parts).lower()
            found_techs = [t for t in KNOWN_TECHS if t.lower() in full_text]

            # 生成技术对
            for i in range(len(found_techs)):
                for j in range(i + 1, len(found_techs)):
                    pair = tuple(sorted([found_techs[i], found_techs[j]]))
                    co_occurrence[pair] += 1

        # 2. 写入或更新TechRelation表
        new_count = 0
        for (tech_a, tech_b), count in co_occurrence.most_common(200):
            # 归一化强度（0-1）
            strength = min(1.0, count / max(len(analyses) * 0.1, 1))

            existing = (
                self.db.query(TechRelation)
                .filter(
                    ((TechRelation.tech_a == tech_a) & (TechRelation.tech_b == tech_b)) |
                    ((TechRelation.tech_a == tech_b) & (TechRelation.tech_b == tech_a))
                )
                .first()
            )

            if existing:
                existing.strength = round(strength, 3)
            else:
                # 使用LLM判断关系类型
                relation_type = self._infer_relation_type(tech_a, tech_b)
                rel = TechRelation(
                    tech_a=tech_a,
                    tech_b=tech_b,
                    strength=round(strength, 3),
                    relation_type=relation_type,
                )
                self.db.add(rel)
                new_count += 1

        self.db.commit()
        logger.info(f"[技术图谱] 构建完成，新增 {new_count} 条关联关系")
        return new_count

    def get_graph_data(
        self, center_tech: Optional[str] = None, depth: int = 2,
    ) -> dict:
        """
        返回关联图谱数据（vis.js格式）
        center_tech: 中心技术节点（None则返回全图）
        depth: 展开深度
        """
        all_relations = self.db.query(TechRelation).all()

        if center_tech:
            # BFS 从中心节点展开
            visited = {center_tech}
            queue = [(center_tech, 0)]
            edges = []

            while queue:
                current, d = queue.pop(0)
                if d >= depth:
                    continue

                for rel in all_relations:
                    other = None
                    if rel.tech_a.lower() == current.lower():
                        other = rel.tech_b
                    elif rel.tech_b.lower() == current.lower():
                        other = rel.tech_a

                    if other and (other not in visited or d + 1 < depth):
                        edges.append(rel)
                        if other not in visited:
                            visited.add(other)
                            queue.append((other, d + 1))
        else:
            edges = all_relations

        # 构建vis.js格式
        nodes_set = set()
        vis_edges = []
        for rel in edges:
            nodes_set.add(rel.tech_a)
            nodes_set.add(rel.tech_b)
            vis_edges.append({
                "from": rel.tech_a,
                "to": rel.tech_b,
                "value": rel.strength,
                "label": rel.relation_type,
            })

        # 节点大小基于关联数量
        node_degree: Counter = Counter()
        for rel in all_relations:
            node_degree[rel.tech_a] += 1
            node_degree[rel.tech_b] += 1

        vis_nodes = [
            {
                "id": tech,
                "label": tech,
                "value": node_degree.get(tech, 1),
                "group": self._get_tech_group(tech),
            }
            for tech in nodes_set
        ]

        return {"nodes": vis_nodes, "edges": vis_edges}

    def suggest_related_techs(self, tech_name: str, top_n: int = 5) -> list[dict]:
        """推荐关联技术（用于学习路径补充）"""
        relations = (
            self.db.query(TechRelation)
            .filter(
                (TechRelation.tech_a == tech_name) |
                (TechRelation.tech_b == tech_name)
            )
            .order_by(TechRelation.strength.desc())
            .limit(top_n)
            .all()
        )

        results = []
        for rel in relations:
            other = rel.tech_b if rel.tech_a == tech_name else rel.tech_a
            results.append({
                "tech": other,
                "strength": rel.strength,
                "relation_type": rel.relation_type,
            })
        return results

    def _infer_relation_type(self, tech_a: str, tech_b: str) -> str:
        """基于预定义规则推断关系类型（轻量级，不依赖LLM）"""
        # 预定义的关系映射
        DEPENDENCY_PAIRS = {
            ("langchain", "rag"), ("llamaindex", "rag"),
            ("pytorch", "transformer"), ("cuda", "vllm"),
            ("docker", "kubernetes"),
        }
        COMPLEMENTARY_PAIRS = {
            ("langchain", "llamaindex"), ("lora", "qlora"),
            ("langfuse", "phoenix"), ("elasticsearch", "向量数据库"),
        }
        SUBSTITUTE_PAIRS = {
            ("tensorflow", "pytorch"), ("bert", "gpt"),
            ("onnx", "tensorrt"),
        }

        pair = {tech_a.lower(), tech_b.lower()}

        for a, b in DEPENDENCY_PAIRS:
            if {a, b} == pair:
                return "dependency"
        for a, b in COMPLEMENTARY_PAIRS:
            if {a, b} == pair:
                return "complementary"
        for a, b in SUBSTITUTE_PAIRS:
            if {a, b} == pair:
                return "substitute"

        return "related"

    def _get_tech_group(self, tech: str) -> str:
        """获取技术分组（用于可视化着色）"""
        tech_lower = tech.lower()
        groups = {
            "llm": ["gpt", "llama", "qwen", "mistral", "bert", "transformer"],
            "framework": ["langchain", "llamaindex", "pytorch", "tensorflow"],
            "inference": ["vllm", "tensorrt", "onnx", "量化", "kv cache", "cuda"],
            "rag": ["rag", "向量数据库", "elasticsearch", "知识图谱"],
            "agent": ["agent", "tool calling", "mcp", "function calling", "react"],
            "training": ["lora", "qlora", "rlhf", "dpo", "fine-tuning"],
            "multimodal": ["stable diffusion", "dall-e", "comfyui", "多模态"],
            "ops": ["docker", "kubernetes", "langfuse", "phoenix", "wandb", "mlflow"],
        }
        for group, members in groups.items():
            if tech_lower in members:
                return group
        return "other"
