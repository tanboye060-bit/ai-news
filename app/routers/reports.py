"""周期报告API（月/季/半年/年）"""
from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session

from app.database import get_db, templates

router = APIRouter()


@router.get("/")
async def list_reports(
    request: Request,
    period_type: str = "monthly",
    db: Session = Depends(get_db),
):
    """周期报告列表页"""
    from app.models import PeriodicReport

    reports = (
        db.query(PeriodicReport)
        .filter(PeriodicReport.period_type == period_type)
        .order_by(PeriodicReport.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "reports.html",
        {"reports": reports, "period_type": period_type},
    )


@router.get("/{report_id}")
async def report_detail(report_id: int, request: Request, db: Session = Depends(get_db)):
    """报告详情页"""
    from app.models import PeriodicReport
    report = db.query(PeriodicReport).filter(PeriodicReport.id == report_id).first()
    if not report:
        return {"error": "报告不存在"}
    return templates.TemplateResponse(
        request,
        "reports.html",
        {"report": report, "detail": True},
    )


@router.post("/generate")
async def generate_report(
    period_type: str = "monthly",
    db: Session = Depends(get_db),
):
    """手动触发生成周期报告"""
    from app.services.report_generator import ReportGenerator
    gen = ReportGenerator(db)
    report = await gen.generate_report(period_type)
    return {"ok": True, "report_id": report.id if report else None}
