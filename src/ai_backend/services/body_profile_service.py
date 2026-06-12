from datetime import datetime, timezone
import asyncio
from typing import Dict, Any, Optional

from supabase import Client
import logging

logger = logging.getLogger(__name__)


class BodyProfileService:
    """
    Wrapper around the `public.user_body_baseline_recovery` table.

    • 한 유저당 1 row (version 이 올라가면 upsert).
    • baseline_state  : 초기/주기적 재평가된 절대 지표
    • recovery_rates  : 시간당(또는 분당) 회복·저하율
    """

    TABLE_NAME = "user_body_baseline_recovery"

    def __init__(self, db_client: Client):
        if db_client is None:
            raise ConnectionError("Supabase client is not initialised.")
        self.db_client = db_client

    # ─────────────────────────────────────────────
    # READ
    # ─────────────────────────────────────────────
    async def get_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Return the latest baseline + recovery blob for the user.
        """
        if not user_id:
            return None

        response = await asyncio.to_thread(
            self.db_client.table(self.TABLE_NAME)
            .select("baseline_state, recovery_rates, version, updated_at")
            .eq("user_id", user_id)
            .maybe_single()
            .execute
        )
        return response.data if response and response.data else None

    # ─────────────────────────────────────────────
    # UPSERT
    # ─────────────────────────────────────────────
    async def upsert_profile(
        self,
        user_id: str,
        baseline_state: Dict[str, Any],
        recovery_rates: Dict[str, Any],
        version: int = 1,
    ) -> bool:
        """
        Insert or update the user's profile.
        Bump `version` whenever you recalculate baseline/recovery (e.g. weekly).
        """
        payload = {
            "user_id": user_id,
            "baseline_state": baseline_state,
            "recovery_rates": recovery_rates,
            "version": version,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

        try:
            await asyncio.to_thread(
                self.db_client.table(self.TABLE_NAME).upsert(payload).execute
            )
            return True
        except Exception as e:
            logger.error(f"Error upserting body profile for user {user_id}: {e}")
            return False