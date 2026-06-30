"""Pydantic请求/响应模型"""
from datetime import datetime
from pydantic import BaseModel
from typing import Optional


# ============================================================
# 文章相关
# ============================================================

class ArticleBase(BaseModel):
    title: str
    summary: Optional[str] = None
    url: str
    source: str

class ArticleCreate(ArticleBase):
    published_at: Optional[datetime] = None

class ArticleResponse(ArticleBase):
    id: int
    translated_summary: Optional[str] = None
    published_at: Optional[datetime] = None
    collected_at: datetime
    is_processed: bool
    language: str

    class Config:
        from_attributes = True


# ============================================================
# 分析相关
# ============================================================

class AnalysisResponse(BaseModel):
    id: int
    article_id: int
    matched_pain_points: Optional[str] = None
    core_solution: Optional[str] = None
    maturity_level: Optional[str] = None
    integration_effort: Optional[str] = None
    expected_benefit: Optional[str] = None
    key_risks: Optional[str] = None
    next_step: Optional[str] = None
    source_links: Optional[str] = None
    relevance_score: float
    created_at: datetime

    class Config:
        from_attributes = True


# ============================================================
# 信源相关
# ============================================================

class SourceResponse(BaseModel):
    id: int
    name: str
    source_type: str
    url: str
    enabled: bool
    last_collected_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ============================================================
# 反馈相关
# ============================================================

class FeedbackCreate(BaseModel):
    analysis_id: int
    rating: str  # accurate / partial / inaccurate
    comment: str = ""


# ============================================================
# 模型追踪
# ============================================================

class AIModelResponse(BaseModel):
    id: int
    name: str
    vendor: Optional[str] = None
    released_at: Optional[datetime] = None
    parameter_size: Optional[str] = None
    dimension_scores: Optional[str] = None
    source_links: Optional[str] = None

    class Config:
        from_attributes = True


# ============================================================
# 周期报告
# ============================================================

class ReportResponse(BaseModel):
    id: int
    period_type: str
    start_date: datetime
    end_date: datetime
    content: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ============================================================
# 职业发展
# ============================================================

class SkillResponse(BaseModel):
    id: int
    name: str
    category: Optional[str] = None
    proficiency: int
    source_type: str
    is_verified: bool
    updated_at: datetime

    class Config:
        from_attributes = True


class SkillUpdate(BaseModel):
    name: str
    category: Optional[str] = None
    proficiency: int = 1


# ============================================================
# 工具推荐
# ============================================================

class ToolResponse(BaseModel):
    id: int
    name: str
    tool_type: str
    description: Optional[str] = None
    github_url: Optional[str] = None
    star_count: int
    pain_point_tags: Optional[str] = None
    recommendation_score: float

    class Config:
        from_attributes = True


# ============================================================
# 收藏与笔记
# ============================================================

class BookmarkCreate(BaseModel):
    article_id: int
    tags: list[str] = []


class NoteCreate(BaseModel):
    article_id: int
    content: str


# ============================================================
# LLM用量
# ============================================================

class LLMUsageResponse(BaseModel):
    total_calls: int
    total_tokens: int
    total_cost: float
    by_purpose: dict
