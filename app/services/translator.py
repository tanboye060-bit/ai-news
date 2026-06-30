"""
英文内容自动翻译
基于deep-translator（免费），仅在非中文文章时触发
"""
from sqlalchemy.orm import Session
from app.models import Article


class TranslatorService:
    """翻译服务"""

    def __init__(self, db: Session = None):
        self.db = db

    def translate_abstract(self, text: str, source_lang: str = "en", target_lang: str = "zh-CN") -> str:
        """翻译文本"""
        if not text or not text.strip():
            return ""

        try:
            from deep_translator import GoogleTranslator
            translator = GoogleTranslator(source=source_lang, target=target_lang)
            # deep-translator限制单次翻译5000字符
            result = translator.translate(text[:5000])
            return result or ""
        except Exception as e:
            print(f"[翻译] 失败: {e}")
            return ""

    def translate_article_if_needed(self, article: Article) -> str:
        """如果文章是英文，自动翻译摘要"""
        if article.language == "zh":
            return article.summary or ""

        if article.translated_summary:
            return article.translated_summary

        translated = self.translate_abstract(article.summary or "")
        if translated and self.db:
            article.translated_summary = translated
            self.db.commit()
        return translated
