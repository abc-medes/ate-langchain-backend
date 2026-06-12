# /Users/home/Developer/ate-langchain-backend/src/ai_backend/services/question_catalog_service.py
from typing import Any, Dict, List, Optional

from supabase import Client

from ai_backend.models.tracking_question_models import TrackingQuestion, TrackingQuestionBatch


class QuestionCatalogService:
    TABLE = "llm_questions"

    def __init__(self, db_client: Client):
        if db_client is None:
            raise ConnectionError("Supabase client not provided")
        self.db = db_client

    async def create_question(self, q: TrackingQuestion, language: str) -> Optional[Dict[str, Any]]:
        row = {
            "question_tag": q.question_tag,
            "category": q.category,
            "system": q.system,
            "metric": q.metric,
            "language": language,
            "question": q.question,
            "options": [opt.dict(exclude_none=True) for opt in q.options],
        }
        res = self.db.table(self.TABLE).upsert(
            row, on_conflict="question_tag,metric,language"
        ).execute()
        return res.data[0] if res and res.data else None

    async def bulk_create_from_llm(self, batch: TrackingQuestionBatch) -> List[Dict[str, Any]]:
        inserted: List[Dict[str, Any]] = []
        for q in batch.questions:
            row = await self.create_question(q, batch.language)
            if row:
                inserted.append(row)
        return inserted

    async def get_by_id(self, question_id: str) -> Optional[Dict[str, Any]]:
        res = self.db.table(self.TABLE).select("*").eq("id", question_id).maybe_single().execute()
        return res.data if res and getattr(res, "data", None) else None

    async def list_by_tag(self, question_tag: str, language: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        q = self.db.table(self.TABLE).select("*").eq("question_tag", question_tag)
        if language:
            q = q.eq("language", language)
        res = q.order("created_at", desc=True).limit(limit).execute()
        return res.data or []

    async def list_recent_tags(self, language: Optional[str] = None, limit: int = 200) -> List[str]:
        q = self.db.table(self.TABLE).select("question_tag,created_at")
        if language:
            q = q.eq("language", language)
        res = q.order("created_at", desc=True).limit(limit).execute()
        rows = res.data or []
        seen = set()
        tags: List[str] = []
        for r in rows:
            tag = (r.get("question_tag") or "").strip()
            if tag and tag not in seen:
                seen.add(tag)
                tags.append(tag)
        return tags
    
    async def get_many_by_ids(self, ids: List[str]) -> List[Dict[str, Any]]:
        if not ids:
            return []
        res = self.db.table(self.TABLE).select("*").in_("id", ids).execute()
        return res.data or []