# /Users/home/Developer/ate-langchain-backend/src/ai_backend/services/user_question_binding_service.py
from typing import Optional, Dict, Any, List
from supabase import Client
from datetime import datetime, timezone

class UserQuestionBindingService:
    TABLE = "user_question_bindings"

    def __init__(self, db_client: Client):
        if db_client is None:
            raise ConnectionError("Supabase client not provided")
        self.db = db_client

    async def record_selection(
        self,
        user_id: str,
        session_id: Optional[str],
        question_id: str,
        question_tag: str,
        option_id: str,
        selection_key: str,
        data_capture: Optional[Dict[str, Any]],
        client_local_timestamp_iso: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        row = {
            "user_id": user_id,
            "session_id": session_id,
            "question_id": question_id,
            "question_tag": question_tag,
            "option_id": option_id,
            "selection_key": selection_key,
            "data_capture": data_capture,
            "client_local_timestamp": client_local_timestamp_iso,
            "status": "selected",
        }
        res = self.db.table(self.TABLE).insert(row).execute()
        return res.data[0] if res and res.data else None

    async def bind_pending_for_user(
        self,
        user_id: str,
        questions: List[Dict[str, Any]],
        generated_for_body_state_at: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Create pending bindings for newly generated canonical questions."""
        if not questions:
            return []
        ts = generated_for_body_state_at or datetime.now(timezone.utc).isoformat()
        rows = []
        for q in questions:
            rows.append({
                "user_id": user_id,
                "question_id": q["id"],
                "question_tag": q.get("question_tag", "general"),
                "system": q.get("system"),
                "metric": q.get("metric"),
                "priority": q.get("priority", 0.0),
                "status": "pending",
                "generated_for_body_state_at": ts,
            })
        # best-effort insert; duplicates blocked by unique index
        res = self.db.table(self.TABLE).insert(rows).execute()
        return res.data or []