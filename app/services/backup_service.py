"""
数据库定时备份
保留最近7天的备份文件
"""
import shutil
from datetime import datetime
from pathlib import Path

from app.config import settings


class BackupService:
    """数据库备份服务"""

    def backup(self):
        """执行数据库备份"""
        db_path = settings.DATABASE_URL.replace("sqlite:///", "")
        backup_dir = settings.BACKUP_DIR
        backup_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_file = backup_dir / f"ai_news_backup_{timestamp}.db"

        try:
            shutil.copy2(db_path, backup_file)
            print(f"[备份] 数据库已备份: {backup_file.name}")

            # 清理旧备份（保留最近N天）
            self._cleanup_old_backups()
        except Exception as e:
            print(f"[备份] 备份失败: {e}")

    def _cleanup_old_backups(self):
        """清理超过保留天数的备份"""
        backup_dir = settings.BACKUP_DIR
        retention_days = settings.BACKUP_RETENTION_DAYS
        cutoff = datetime.now().timestamp() - retention_days * 86400

        for f in backup_dir.glob("ai_news_backup_*.db"):
            if f.stat().st_mtime < cutoff:
                f.unlink()
                print(f"[备份] 清理旧备份: {f.name}")
