"""MCP/Tools推荐引擎"""
import json
import yaml
from sqlalchemy.orm import Session
from app.models import ToolRecommendation
from app.config import settings


class MCPToolRecommender:
    """MCP/Tools推荐服务"""

    def __init__(self, db: Session):
        self.db = db

    def recommend_by_pain_points(self, pain_point_ids: list = None) -> list:
        """根据痛点推荐工具"""
        query = self.db.query(ToolRecommendation).order_by(ToolRecommendation.recommendation_score.desc())
        if pain_point_ids:
            for pp in pain_point_ids:
                query = query.filter(ToolRecommendation.pain_point_tags.contains(pp))
        return [
            {
                "id": t.id, "name": t.name, "type": t.tool_type,
                "description": t.description, "github_url": t.github_url,
                "stars": t.star_count, "score": t.recommendation_score,
            }
            for t in query.limit(20).all()
        ]

    async def discover_new_tools(self) -> list:
        """从GitHub Trending发现新工具（stub）"""
        return []

    def load_registry(self):
        """从YAML加载工具注册表到数据库"""
        try:
            with open(settings.TOOLS_REGISTRY_FILE, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)

            for tool in data.get("tools", []):
                existing = self.db.query(ToolRecommendation).filter(
                    ToolRecommendation.name == tool["name"]
                ).first()
                if not existing:
                    rec = ToolRecommendation(
                        name=tool["name"],
                        tool_type=tool.get("type", "Library"),
                        description=tool.get("description", ""),
                        use_cases=tool.get("use_cases", ""),
                        github_url=tool.get("github_url", ""),
                        doc_url=tool.get("doc_url", ""),
                        star_count=tool.get("star_count", 0),
                        pain_point_tags=json.dumps(tool.get("pain_point_tags", []), ensure_ascii=False),
                        recommendation_score=tool.get("score", 5.0),
                    )
                    self.db.add(rec)
            self.db.commit()
        except FileNotFoundError:
            print("[工具] tools_registry.yaml 未找到，跳过")
