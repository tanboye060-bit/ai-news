"""
语义搜索引擎
基于sentence-transformers生成本地向量，结合FTS5实现混合搜索
"""
import json
import logging
import numpy as np
from typing import Optional
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal
from app.models import Article, ArticleEmbedding, Analysis

logger = logging.getLogger(__name__)

# 延迟加载模型（首次调用时才加载）
_embedding_model = None


def _get_model():
    """延迟加载sentence-transformers模型"""
    global _embedding_model
    if _embedding_model is None:
        try:
            from sentence_transformers import SentenceTransformer
            _embedding_model = SentenceTransformer(settings.EMBEDDING_MODEL)
            logger.info(f"[语义搜索] 模型已加载: {settings.EMBEDDING_MODEL}")
        except Exception as e:
            logger.error(f"[语义搜索] 模型加载失败: {e}")
            raise
    return _embedding_model


class SemanticSearchService:
    """语义搜索服务"""

    def generate_embedding(self, text_content: str) -> Optional[list[float]]:
        """生成文本向量"""
        try:
            model = _get_model()
            embedding = model.encode(text_content, normalize_embeddings=True)
            return embedding.tolist()
        except Exception as e:
            logger.error(f"[语义搜索] 向量生成失败: {e}")
            return None

    def index_article(self, article_id: int) -> bool:
        """为新文章生成embedding并存入数据库"""
        db = SessionLocal()
        try:
            article = db.query(Article).filter(Article.id == article_id).first()
            if not article:
                return False

            # 拼接文本：标题 + 摘要 + 翻译摘要
            text_parts = [article.title]
            if article.summary:
                text_parts.append(article.summary)
            if article.translated_summary:
                text_parts.append(article.translated_summary)

            # 加入分析结果
            analysis = db.query(Analysis).filter(Analysis.article_id == article_id).first()
            if analysis:
                if analysis.core_solution:
                    text_parts.append(analysis.core_solution)
                if analysis.matched_pain_points:
                    text_parts.append(analysis.matched_pain_points)

            text_content = " ".join(text_parts)
            embedding = self.generate_embedding(text_content)
            if not embedding:
                return False

            # 写入或更新
            existing = db.query(ArticleEmbedding).filter(
                ArticleEmbedding.article_id == article_id
            ).first()
            if existing:
                existing.embedding = json.dumps(embedding)
                existing.model_version = settings.EMBEDDING_MODEL
            else:
                ae = ArticleEmbedding(
                    article_id=article_id,
                    embedding=json.dumps(embedding),
                    model_version=settings.EMBEDDING_MODEL,
                )
                db.add(ae)
            db.commit()
            return True
        except Exception as e:
            logger.error(f"[语义搜索] 索引文章 {article_id} 失败: {e}")
            db.rollback()
            return False
        finally:
            db.close()

    def semantic_search(self, query: str, top_k: int = 20) -> list[dict]:
        """纯语义向量搜索，返回最相关的Top K文章ID及分数"""
        try:
            query_embedding = self.generate_embedding(query)
            if not query_embedding:
                return []

            query_vec = np.array(query_embedding)
            db = SessionLocal()
            try:
                all_embeddings = db.query(ArticleEmbedding).all()
                if not all_embeddings:
                    return []

                # 计算余弦相似度（向量已归一化，直接点积）
                scores = []
                for ae in all_embeddings:
                    try:
                        vec = np.array(json.loads(ae.embedding))
                        score = float(np.dot(query_vec, vec))
                        scores.append((ae.article_id, score))
                    except Exception:
                        continue

                # 按分数降序排序
                scores.sort(key=lambda x: x[1], reverse=True)
                return [
                    {"article_id": aid, "score": round(s, 4)}
                    for aid, s in scores[:top_k]
                ]
            finally:
                db.close()
        except Exception as e:
            logger.error(f"[语义搜索] 搜索失败: {e}")
            return []

    def fts_search(self, query: str, top_k: int = 20) -> list[dict]:
        """FTS5关键词搜索"""
        db = SessionLocal()
        try:
            # 对查询进行分词处理，用OR连接
            terms = query.strip().split()
            fts_query = " OR ".join(terms)

            sql = text("""
                SELECT article_id, rank
                FROM article_fts
                WHERE article_fts MATCH :query
                ORDER BY rank
                LIMIT :limit
            """)
            results = db.execute(sql, {"query": fts_query, "limit": top_k}).fetchall()
            return [
                {"article_id": int(r[0]), "score": round(-float(r[1]), 4)}
                for r in results
            ]
        except Exception as e:
            logger.error(f"[FTS搜索] 搜索失败: {e}")
            return []
        finally:
            db.close()

    def hybrid_search(self, query: str, top_k: int = 20,
                      semantic_weight: float = 0.6,
                      fts_weight: float = 0.4) -> list[dict]:
        """
        混合搜索：FTS5关键词搜索 + 语义向量搜索
        使用RRF（Reciprocal Rank Fusion）融合两路结果
        """
        # 获取两路结果
        semantic_results = self.semantic_search(query, top_k=top_k * 2)
        fts_results = self.fts_search(query, top_k=top_k * 2)

        # RRF融合
        k = 60  # RRF常数
        scores: dict[int, float] = {}

        for rank, item in enumerate(semantic_results):
            aid = item["article_id"]
            scores[aid] = scores.get(aid, 0) + semantic_weight / (k + rank + 1)

        for rank, item in enumerate(fts_results):
            aid = item["article_id"]
            scores[aid] = scores.get(aid, 0) + fts_weight / (k + rank + 1)

        # 排序取Top K
        sorted_results = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [
            {"article_id": aid, "score": round(s, 6)}
            for aid, s in sorted_results[:top_k]
        ]

    def reindex_all(self) -> dict:
        """全量重建索引"""
        db = SessionLocal()
        try:
            articles = db.query(Article).all()
            total = len(articles)
            success = 0
            failed = 0
            for article in articles:
                if self.index_article(article.id):
                    success += 1
                else:
                    failed += 1
            return {"total": total, "success": success, "failed": failed}
        finally:
            db.close()

    def update_fts_index(self, article_id: int):
        """更新FTS5索引"""
        db = SessionLocal()
        try:
            article = db.query(Article).filter(Article.id == article_id).first()
            if not article:
                return

            # 获取分析内容
            analysis = db.query(Analysis).filter(Analysis.article_id == article_id).first()
            analysis_content = ""
            if analysis:
                parts = []
                if analysis.core_solution:
                    parts.append(analysis.core_solution)
                if analysis.expected_benefit:
                    parts.append(analysis.expected_benefit)
                analysis_content = " ".join(parts)

            # 先删除旧记录
            db.execute(text("DELETE FROM article_fts WHERE article_id = :aid"),
                       {"aid": str(article_id)})

            # 插入新记录
            db.execute(text("""
                INSERT INTO article_fts (article_id, title, summary, translated_summary, analysis_content)
                VALUES (:aid, :title, :summary, :ts, :ac)
            """), {
                "aid": str(article_id),
                "title": article.title or "",
                "summary": article.summary or "",
                "ts": article.translated_summary or "",
                "ac": analysis_content,
            })
            db.commit()
        except Exception as e:
            logger.error(f"[FTS] 更新索引失败 article_id={article_id}: {e}")
            db.rollback()
        finally:
            db.close()


# 单例
semantic_search = SemanticSearchService()
