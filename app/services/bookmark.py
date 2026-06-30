"""
收藏与笔记管理
支持文章收藏、个人批注、与绩效素材联动
"""
from datetime import datetime
from typing import List
from sqlalchemy.orm import Session

from app.models import Bookmark, Note, Article


class BookmarkService:
    """收藏与笔记服务"""

    def __init__(self, db: Session):
        self.db = db

    def bookmark_article(self, article_id: int, tags: List[str] = None):
        """收藏文章"""
        existing = self.db.query(Bookmark).filter(Bookmark.article_id == article_id).first()
        if existing:
            if tags:
                existing.tags = ",".join(tags)
                self.db.commit()
            return existing

        bm = Bookmark(
            article_id=article_id,
            tags=",".join(tags) if tags else "",
            created_at=datetime.now(),
        )
        self.db.add(bm)
        self.db.commit()
        return bm

    def add_note(self, article_id: int, content: str):
        """添加笔记/批注"""
        note = Note(
            article_id=article_id,
            content=content,
            created_at=datetime.now(),
        )
        self.db.add(note)
        self.db.commit()
        return note

    def get_bookmarks(self, tag: str = None) -> List[Bookmark]:
        """获取收藏列表"""
        query = self.db.query(Bookmark).join(Article).order_by(Bookmark.created_at.desc())
        if tag:
            query = query.filter(Bookmark.tags.contains(tag))
        return query.all()

    def link_to_achievement(self, note_id: int, achievement_id: int):
        """将笔记关联到绩效素材"""
        note = self.db.query(Note).filter(Note.id == note_id).first()
        if note:
            note.linked_achievement_id = achievement_id
            self.db.commit()
