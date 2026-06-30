"""报告导出服务（Markdown/PDF）"""
import json
from pathlib import Path
from datetime import datetime
from sqlalchemy.orm import Session

from app.models import PeriodicReport
from app.config import settings


class Exporter:
    """报告导出器"""

    def __init__(self, db: Session):
        self.db = db

    def export_report_md(self, report_id: int) -> Path | None:
        """导出为Markdown"""
        report = self.db.query(PeriodicReport).filter(PeriodicReport.id == report_id).first()
        if not report:
            return None

        export_dir = settings.EXPORT_DIR
        export_dir.mkdir(parents=True, exist_ok=True)

        filename = f"report_{report.period_type}_{report.start_date.strftime('%Y%m%d')}.md"
        filepath = export_dir / filename

        content = f"# {report.period_type} 技术情报报告\n\n"
        content += f"**周期**: {report.start_date.strftime('%Y-%m-%d')} ~ {report.end_date.strftime('%Y-%m-%d')}\n\n"
        content += f"**生成时间**: {report.created_at.strftime('%Y-%m-%d %H:%M')}\n\n"
        content += "---\n\n"
        content += report.content or "（报告内容为空）"

        filepath.write_text(content, encoding="utf-8")
        return filepath

    def export_report_pdf(self, report_id: int) -> Path | None:
        """导出为PDF（通过pdfkit）"""
        md_path = self.export_report_md(report_id)
        if not md_path:
            return None

        try:
            import pdfkit
            pdf_path = md_path.with_suffix(".pdf")
            pdfkit.from_file(str(md_path), str(pdf_path))
            return pdf_path
        except Exception as e:
            print(f"[导出] PDF导出失败（可能未安装wkhtmltopdf）: {e}")
            return None
