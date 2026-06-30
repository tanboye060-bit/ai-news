"""报告导出API"""
from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database import get_db

router = APIRouter()


@router.get("/{report_id}")
async def export_report(
    report_id: int,
    format: str = Query(default="md"),
    db: Session = Depends(get_db),
):
    """导出报告（支持MD和PDF）"""
    from app.services.exporter import Exporter
    exp = Exporter(db)

    if format == "pdf":
        path = exp.export_report_pdf(report_id)
        if path:
            return FileResponse(path, media_type="application/pdf", filename=path.name)
    else:
        path = exp.export_report_md(report_id)
        if path:
            return FileResponse(path, media_type="text/markdown", filename=path.name)

    return {"error": "导出失败"}
