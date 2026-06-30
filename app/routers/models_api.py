"""模型对比与雷达图API"""
import json
from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session

from app.database import get_db, templates

router = APIRouter()


@router.get("/")
async def model_compare(request: Request, db: Session = Depends(get_db)):
    """模型综合排名+雷达图对比页"""
    from app.services.model_tracker import ModelTracker

    tracker = ModelTracker(db)
    # 自动填充缺失的主流模型
    added = tracker.auto_populate_models()
    if added:
        print(f"[模型] 自动填充了 {added} 个主流模型")

    ranking = tracker.get_ranking()

    return templates.TemplateResponse(
        request,
        "model_compare.html",
        {"ranking": ranking},
    )


@router.post("/refresh")
async def refresh_models(db: Session = Depends(get_db)):
    """联网拉取最新模型数据并刷新排名"""
    from app.services.model_tracker import ModelTracker

    tracker = ModelTracker(db)
    result = await tracker.fetch_latest_models()
    # 刷新后重新获取排名
    ranking = tracker.get_ranking()
    return {"ok": True, **result, "ranking": ranking}


@router.get("/ranking")
async def model_ranking(db: Session = Depends(get_db)):
    """获取模型综合排名（JSON）"""
    from app.services.model_tracker import ModelTracker
    tracker = ModelTracker(db)
    tracker.auto_populate_models()
    return tracker.get_ranking()


@router.get("/radar-data")
async def radar_data(model_ids: str = "", db: Session = Depends(get_db)):
    """获取指定模型的雷达图数据（JSON）"""
    from app.models import AIModel

    ids = [int(x) for x in model_ids.split(",") if x.strip().isdigit()]
    models = db.query(AIModel).filter(AIModel.id.in_(ids)).all() if ids else []

    return {
        "labels": ["推理速度", "代码能力", "数学推理", "多语言", "长上下文", "指令遵循", "安全对齐"],
        "datasets": [
            {
                "label": m.name,
                "data": json.loads(m.dimension_scores) if m.dimension_scores else [0]*7,
            }
            for m in models
        ],
    }
