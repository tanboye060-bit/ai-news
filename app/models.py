"""
SQLAlchemy数据模型
涵盖：文章、分析、信源、痛点、报告、模型追踪、LLM用量、反馈、
      技能、JD、技术关系、绩效素材、周报、工具推荐、收藏、笔记、向量
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Float, Boolean, DateTime,
    ForeignKey, JSON, BigInteger,
)
from sqlalchemy.orm import relationship

from app.database import Base


# ============================================================
# 核心内容模型
# ============================================================

class Article(Base):
    """文章表"""
    __tablename__ = "articles"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False, index=True)
    summary = Column(Text, nullable=True)
    translated_summary = Column(Text, nullable=True)  # 中文翻译摘要
    ai_summary = Column(Text, nullable=True)  # LLM生成的精炼摘要
    url = Column(String(1000), unique=True, nullable=False, index=True)
    source = Column(String(200), nullable=False)  # 来源名称
    published_at = Column(DateTime, nullable=True)
    collected_at = Column(DateTime, default=datetime.now, index=True)
    is_processed = Column(Boolean, default=False, index=True)  # 是否已分析
    language = Column(String(10), default="en")  # 原始语言

    # 关联
    analysis = relationship("Analysis", back_populates="article", uselist=False, cascade="all, delete-orphan")
    bookmarks = relationship("Bookmark", back_populates="article", cascade="all, delete-orphan")
    notes = relationship("Note", back_populates="article", cascade="all, delete-orphan")


class Analysis(Base):
    """AI分析结果表"""
    __tablename__ = "analyses"

    id = Column(Integer, primary_key=True, index=True)
    article_id = Column(Integer, ForeignKey("articles.id"), unique=True, nullable=False)
    matched_pain_points = Column(Text, nullable=True)  # JSON列表：匹配到的痛点ID
    core_solution = Column(Text, nullable=True)  # 核心方案一句话
    maturity_level = Column(String(50), nullable=True)  # 论文/Demo/生产可用/行业标准
    integration_effort = Column(String(50), nullable=True)  # <1天/1-3天/1周+/需重构
    expected_benefit = Column(Text, nullable=True)  # 预期收益描述
    key_risks = Column(Text, nullable=True)  # JSON列表：风险点
    next_step = Column(Text, nullable=True)  # 下一步验证建议
    source_links = Column(Text, nullable=True)  # JSON列表：来源链接
    relevance_score = Column(Float, default=0.0)  # 相关性评分 0-1
    raw_llm_response = Column(Text, nullable=True)  # 原始LLM输出（调试用）
    created_at = Column(DateTime, default=datetime.now)

    article = relationship("Article", back_populates="analysis")
    feedbacks = relationship("AnalysisFeedback", back_populates="analysis", cascade="all, delete-orphan")


# ============================================================
# 信源与痛点配置
# ============================================================

class Source(Base):
    """信源表"""
    __tablename__ = "sources"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    source_type = Column(String(50), nullable=False)  # arxiv / hf / github / rss / custom
    url = Column(String(1000), nullable=False)
    enabled = Column(Boolean, default=True)
    collect_frequency = Column(String(50), default="daily")  # daily / weekly
    last_collected_at = Column(DateTime, nullable=True)
    last_etag = Column(String(200), nullable=True)  # 用于增量采集


class PainPoint(Base):
    """痛点表"""
    __tablename__ = "pain_points"

    id = Column(String(100), primary_key=True)  # 如 RAG_RECALL_LOW
    name = Column(String(200), nullable=False)
    category = Column(String(200), nullable=False)
    keywords = Column(Text, nullable=True)  # JSON列表
    exclude_keywords = Column(Text, nullable=True)  # JSON列表


# ============================================================
# 报告与模型追踪
# ============================================================

class PeriodicReport(Base):
    """周期报告表"""
    __tablename__ = "periodic_reports"

    id = Column(Integer, primary_key=True, index=True)
    period_type = Column(String(20), nullable=False, index=True)  # monthly/quarterly/semi_annual/annual
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    content = Column(Text, nullable=True)  # JSON格式的完整报告内容
    top_articles = Column(Text, nullable=True)  # JSON列表：Top N精选文章ID
    created_at = Column(DateTime, default=datetime.now)


class AIModel(Base):
    """模型追踪表"""
    __tablename__ = "ai_models"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, index=True)
    vendor = Column(String(200), nullable=True)
    released_at = Column(DateTime, nullable=True)
    parameter_size = Column(String(50), nullable=True)  # 如 "70B", "7B"
    dimension_scores = Column(Text, nullable=True)  # JSON: [推理速度,代码,数学,多语言,长上下文,指令,安全]
    source_links = Column(Text, nullable=True)  # JSON列表：来源链接
    related_article_ids = Column(Text, nullable=True)  # JSON列表
    created_at = Column(DateTime, default=datetime.now)


# ============================================================
# LLM用量与反馈
# ============================================================

class LLMUsage(Base):
    """LLM调用记录表"""
    __tablename__ = "llm_usages"

    id = Column(Integer, primary_key=True, index=True)
    model = Column(String(200), nullable=False)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    cost = Column(Float, default=0.0)  # 费用估算（元）
    purpose = Column(String(50), nullable=True)  # analysis/report/translation/scoring
    called_at = Column(DateTime, default=datetime.now, index=True)


class AnalysisFeedback(Base):
    """分析反馈表"""
    __tablename__ = "analysis_feedbacks"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("analyses.id"), nullable=False)
    rating = Column(String(20), nullable=False)  # accurate / partial / inaccurate
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    analysis = relationship("Analysis", back_populates="feedbacks")


# ============================================================
# 职业发展模型
# ============================================================

class UserSkill(Base):
    """用户技能表"""
    __tablename__ = "user_skills"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, unique=True)
    category = Column(String(100), nullable=True)  # RAG/推理/Agent/...
    proficiency = Column(Integer, default=1)  # 1-5
    source_type = Column(String(20), default="auto")  # auto / manual
    is_verified = Column(Boolean, default=False)  # 是否已验证
    related_article_ids = Column(Text, nullable=True)  # JSON列表
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class JobDescription(Base):
    """招聘JD表"""
    __tablename__ = "job_descriptions"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    company = Column(String(200), nullable=True)
    salary_range = Column(String(100), nullable=True)  # 如 "25k-40k"
    skill_requirements = Column(Text, nullable=True)  # JSON列表
    experience_requirement = Column(String(50), nullable=True)
    platform = Column(String(100), nullable=True)  # boss / lagou / ...
    url = Column(String(1000), nullable=True)
    collected_at = Column(DateTime, default=datetime.now, index=True)


class TechRelation(Base):
    """技术关联关系表"""
    __tablename__ = "tech_relations"

    id = Column(Integer, primary_key=True, index=True)
    tech_a = Column(String(200), nullable=False, index=True)
    tech_b = Column(String(200), nullable=False, index=True)
    strength = Column(Float, default=0.5)  # 关联强度 0-1
    relation_type = Column(String(50), default="related")  # dependency/complementary/substitute/prerequisite


class Achievement(Base):
    """绩效素材表"""
    __tablename__ = "achievements"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    related_techs = Column(Text, nullable=True)  # JSON列表
    related_article_ids = Column(Text, nullable=True)  # JSON列表
    business_impact = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now, index=True)


class WeeklyReport(Base):
    """周报表"""
    __tablename__ = "weekly_reports"

    id = Column(Integer, primary_key=True, index=True)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    content = Column(Text, nullable=True)  # JSON格式
    created_at = Column(DateTime, default=datetime.now)


# ============================================================
# 工具推荐
# ============================================================

class ToolRecommendation(Base):
    """MCP/Tools推荐表"""
    __tablename__ = "tool_recommendations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, unique=True)
    tool_type = Column(String(50), nullable=False)  # MCP / CLI / Library / Plugin
    description = Column(Text, nullable=True)
    use_cases = Column(Text, nullable=True)  # 适用场景
    github_url = Column(String(1000), nullable=True)
    doc_url = Column(String(1000), nullable=True)
    star_count = Column(Integer, default=0)
    pain_point_tags = Column(Text, nullable=True)  # JSON列表：关联痛点
    recommendation_score = Column(Float, default=0.0)
    related_article_ids = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


# ============================================================
# 收藏与笔记
# ============================================================

class Bookmark(Base):
    """收藏表"""
    __tablename__ = "bookmarks"

    id = Column(Integer, primary_key=True, index=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False)
    tags = Column(Text, nullable=True)  # 逗号分隔的标签
    created_at = Column(DateTime, default=datetime.now)

    article = relationship("Article", back_populates="bookmarks")


class Note(Base):
    """笔记/批注表"""
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False)
    content = Column(Text, nullable=False)
    linked_achievement_id = Column(Integer, nullable=True)  # 关联绩效素材
    created_at = Column(DateTime, default=datetime.now)

    article = relationship("Article", back_populates="notes")


# ============================================================
# 语义搜索向量
# ============================================================

class ArticleEmbedding(Base):
    """文章向量表（用于语义搜索）"""
    __tablename__ = "article_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    article_id = Column(Integer, ForeignKey("articles.id"), unique=True, nullable=False)
    embedding = Column(Text, nullable=True)  # 向量序列化存储（JSON数组）
    model_version = Column(String(100), nullable=True)  # 使用的embedding模型版本
    created_at = Column(DateTime, default=datetime.now)


# ============================================================
# 薪资调查数据
# ============================================================

class SalarySurvey(Base):
    """薪资调查数据表（来自BOSS直聘/猎聘/51job/职友集等平台）"""
    __tablename__ = "salary_surveys"

    id = Column(Integer, primary_key=True, index=True)
    job_title = Column(String(200), nullable=False, index=True)  # 岗位名称：AI工程师/算法工程师/...
    platform = Column(String(50), nullable=False, index=True)     # 数据来源平台：boss/liepin/51job/jobui/bing
    salary_min_k = Column(Float, nullable=True)    # 薪资下限（K/月）
    salary_max_k = Column(Float, nullable=True)    # 薪资上限（K/月）
    avg_salary_k = Column(Float, nullable=True)    # 平均薪资（K/月）
    median_salary_k = Column(Float, nullable=True) # 中位数薪资（K/月）
    sample_count = Column(Integer, nullable=True)  # 样本数量
    city = Column(String(50), nullable=True, default="全国")  # 城市
    experience_level = Column(String(50), nullable=True)  # 经验级别：应届生/1-3年/3-5年/5-10年/不限
    education_level = Column(String(50), nullable=True)   # 学历要求：大专/本科/硕士/博士/不限
    salary_distribution = Column(Text, nullable=True)  # JSON: 薪资区间分布 {"6-8K": "5.1%", "8-10K": "8.8%", ...}
    description = Column(Text, nullable=True)            # 平台原始描述文本
    source_url = Column(String(1000), nullable=True)     # 数据来源URL
    collected_at = Column(DateTime, default=datetime.now, index=True)  # 采集时间
