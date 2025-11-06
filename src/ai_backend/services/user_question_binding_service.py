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
        question_id: str,
        *,
        session_id: Optional[str],
        option_id: str,
        selection_key: str,
        data_capture: Optional[Dict[str, Any]],
        client_local_timestamp_iso: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """Update the existing pending binding to selected with the chosen option and time."""
        payload = {
            "option_id": option_id,
            "selection_key": selection_key,
            "data_capture": data_capture,
            "client_local_timestamp": client_local_timestamp_iso,
            "status": "selected",
            "answered_at": datetime.now(timezone.utc).isoformat(),
        }

        q = (
            self.db.table(self.TABLE)
            .update(payload)
            .eq("user_id", user_id)
            .eq("question_id", question_id)
            .eq("status", "pending")
        )
        if session_id is None:
            q = q.is_("session_id", None)
        else:
            q = q.eq("session_id", session_id)

        res = q.execute()
        return res.data[0] if res and getattr(res, "data", None) else None

    async def bind_pending_for_user(
        self,
        user_id: str,
        questions: List[Dict[str, Any]],
        generated_for_body_state_at: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if not questions:
            return []
        ts = generated_for_body_state_at or datetime.now(timezone.utc).isoformat()

        # Avoid duplicate unique constraint violations by skipping bindings
        # that already exist as pending for this user and question.
        question_ids: List[str] = [q["id"] for q in questions if q.get("id")]
        existing_pending: List[str] = []
        if question_ids:
            existing_res = (
                self.db.table(self.TABLE)
                .select("question_id")
                .eq("user_id", user_id)
                .eq("status", "pending")
                .in_("question_id", question_ids)
                .execute()
            )
            existing_rows = existing_res.data or []
            existing_pending = [r.get("question_id") for r in existing_rows if r.get("question_id")]

        rows_to_insert: List[Dict[str, Any]] = []
        for q in questions:
            qid = q.get("id")
            if not qid or qid in existing_pending:
                continue
            rows_to_insert.append({
                "user_id": user_id,
                "session_id": session_id,
                "question_id": qid,
                "question_tag": q.get("question_tag", "general"),
                "system": q.get("system"),
                "metric": q.get("metric"),
                "priority": q.get("priority", 0.0),
                "status": "pending",
                "generated_for_body_state_at": ts,
            })

        if not rows_to_insert:
            return []

        # Use insert (not upsert) since we filtered duplicates above
        res = self.db.table(self.TABLE).insert(rows_to_insert).execute()
        return res.data or []

    async def latest_pending_generation_ts(self, user_id: str) -> Optional[str]:
        res = (
            self.db.table(self.TABLE)
            .select("generated_for_body_state_at")
            .eq("user_id", user_id)
            .eq("status", "pending")
            .order("generated_for_body_state_at", desc=True)
            .limit(1)
            .maybe_single()
            .execute()
        )
        return (res.data or {}).get("generated_for_body_state_at") if res and getattr(res, "data", None) else None

    async def list_pending_question_ids(self, user_id: str, limit: int = 20) -> List[str]:
        res = (
            self.db.table(self.TABLE)
            .select("question_id")
            .eq("user_id", user_id)
            .eq("status", "pending")
            .order("generated_for_body_state_at", desc=True)
            .limit(limit)
            .execute()
        )
        rows = res.data or []
        return [r["question_id"] for r in rows if r.get("question_id")]