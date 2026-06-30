"""周报API"""
from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session

from app.database import get_db, templates

router = APIRouter()


@router.get("/")
async def weekly_reports(request: Request, db: Session = Depends(get_db)):
    """周报列表页"""
    from app.models import WeeklyReport, Achievement
    reports = db.query(WeeklyReport).order_by(WeeklyReport.created_at.desc()).all()
    achievements = db.query(Achievement).order_by(Achievement.created_at.desc()).limit(20).all()
    return templates.TemplateResponse(
        request,
        "weekly_report.html",
        {"reports": reports, "achievements": achievements},
    )


@router.post("/generate")
async def generate_weekly(db: Session = Depends(get_db)):
    """手动生成周报"""
    from app.career.weekly_report import WeeklyReportGenerator
    gen = WeeklyReportGenerator(db)
    report = await gen.generate_weekly_report()
    return {"ok": True, "report_id": report.id if report else None}
