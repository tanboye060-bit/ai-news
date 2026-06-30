"""收藏与笔记API"""
from fastapi import APIRouter, Request, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db, templates

router = APIRouter()


class BookmarkInput(BaseModel):
    article_id: int
    tags: list[str] = []


class NoteInput(BaseModel):
    article_id: int
    content: str


@router.get("/")
async def list_bookmarks(request: Request, tag: str = "", db: Session = Depends(get_db)):
    """收藏列表页"""
    from app.models import Bookmark, Article

    query = db.query(Bookmark).join(Article).order_by(Bookmark.created_at.desc())
    if tag:
        query = query.filter(Bookmark.tags.contains(tag))

    bookmarks = query.all()
    # 获取所有标签用于标签云
    all_bookmarks = db.query(Bookmark).all()
    tag_cloud = {}
    for b in all_bookmarks:
        if b.tags:
            for t in b.tags.split(","):
                t = t.strip()
                if t:
                    tag_cloud[t] = tag_cloud.get(t, 0) + 1

    return templates.TemplateResponse(
        request,
        "bookmarks.html",
        {"bookmarks": bookmarks, "tag_cloud": tag_cloud, "current_tag": tag},
    )


@router.post("/")
async def add_bookmark(data: BookmarkInput, db: Session = Depends(get_db)):
    """收藏文章"""
    from app.services.bookmark import BookmarkService
    svc = BookmarkService(db)
    svc.bookmark_article(data.article_id, data.tags)
    return {"ok": True}


@router.post("/notes")
async def add_note(data: NoteInput, db: Session = Depends(get_db)):
    """添加笔记"""
    from app.services.bookmark import BookmarkService
    svc = BookmarkService(db)
    svc.add_note(data.article_id, data.content)
    return {"ok": True}


@router.delete("/{bookmark_id}")
async def remove_bookmark(bookmark_id: int, db: Session = Depends(get_db)):
    """取消收藏"""
    from app.models import Bookmark
    bm = db.query(Bookmark).filter(Bookmark.id == bookmark_id).first()
    if bm:
        db.delete(bm)
        db.commit()
    return {"ok": True}
