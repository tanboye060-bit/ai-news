"""分析反馈API"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db

router = APIRouter()


class FeedbackInput(BaseModel):
    analysis_id: int
    rating: str  # accurate / partial / inaccurate
    comment: str = ""


@router.post("/")
async def submit_feedback(data: FeedbackInput, db: Session = Depends(get_db)):
    """提交分析反馈"""
    from app.services.feedback import FeedbackService
    svc = FeedbackService(db)
    svc.submit_feedback(data.analysis_id, data.rating, data.comment)
    return {"ok": True}


@router.get("/stats")
async def feedback_stats(db: Session = Depends(get_db)):
    """反馈统计"""
    from app.services.feedback import FeedbackService
    svc = FeedbackService(db)
    return svc.get_feedback_stats()
