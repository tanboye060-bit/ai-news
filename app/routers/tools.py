"""MCP/Tools推荐API"""
from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session

from app.database import get_db, templates

router = APIRouter()


@router.get("/")
async def list_tools(
    request: Request,
    tool_type: str = "",
    pain_point: str = "",
    db: Session = Depends(get_db),
):
    """工具列表页"""
    from app.models import ToolRecommendation

    query = db.query(ToolRecommendation)
    if tool_type:
        query = query.filter(ToolRecommendation.tool_type == tool_type)
    if pain_point:
        query = query.filter(ToolRecommendation.pain_point_tags.contains(pain_point))

    tools = query.order_by(ToolRecommendation.recommendation_score.desc()).all()
    return templates.TemplateResponse(
        request,
        "tools.html",
        {"tools": tools, "tool_type": tool_type, "pain_point": pain_point},
    )


@router.get("/recommend")
async def recommend_tools(db: Session = Depends(get_db)):
    """个性化推荐（基于用户技能画像+当前痛点）"""
    from app.services.mcp_tool_recommender import MCPToolRecommender
    rec = MCPToolRecommender(db)
    return rec.recommend_by_pain_points()


@router.post("/discover")
async def discover_tools(db: Session = Depends(get_db)):
    """触发新工具发现"""
    from app.services.mcp_tool_recommender import MCPToolRecommender
    rec = MCPToolRecommender(db)
    new_tools = await rec.discover_new_tools()
    return {"ok": True, "new_count": len(new_tools)}
