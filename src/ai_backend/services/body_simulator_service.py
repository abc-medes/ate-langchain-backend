import asyncio
import time
import json
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, List
from fastapi import Depends
import redis
from supabase import Client

from ai_backend.redis.snapshot import get_snapshot, set_snapshot
from ai_backend.utils.health_score import calculate_overall_health_score
import logging

logger = logging.getLogger(__name__)

class BodySimulatorService:
    """
    Service for managing user body state snapshots in the database.
    Handles CRUD operations for the 'user_body_state_snapshots' table.
    """

    TABLE_NAME = "user_body_state_snapshots"

    _ORGAN_REACTION_DURATION_SEC: dict[str, int] = {
        "Brain":       int(timedelta(minutes=5).total_seconds()),      # 5  min
        "Nervous":     int(timedelta(minutes=5).total_seconds()),      # 5  min
        "Heart":       int(timedelta(minutes=10).total_seconds()),     # 10 min
        "Lungs":       int(timedelta(minutes=10).total_seconds()),     # 10 min
        "Kidneys":     int(timedelta(minutes=30).total_seconds()),     # 30 min
        "Liver":       int(timedelta(hours=1).total_seconds()),        # 1  h
        "Stomach":     int(timedelta(hours=1, minutes=30).total_seconds()),  # 1.5 h
        "Intestines":  int(timedelta(hours=2).total_seconds()),        # 2  h
        "Endocrine":   int(timedelta(hours=6).total_seconds()),        # 6  h
    }

    def __init__(self, db_client: Client, redis_cli: redis.Redis):
        if db_client is None:
            raise ConnectionError("A valid Supabase client was not provided to BodySimulatorService.")
        self.db_client = db_client
        self.redis_cli = redis_cli

    async def store_user_body_state(
        self, user_id: str, body_state: Dict[str, Any], session_id: Optional[str] = None, local_timestamp_str: Optional[str] = None
    ) -> bool:
        """
        Upserts the full body state for a user, using the current time as the timestamp.

        Args:
            user_id: The ID of the user.
            body_state: The full JSON body state (e.g., {"Brain": {...}, ...}).

        Returns:
            True if successful, False otherwise.
        """
        if not user_id or not isinstance(body_state, dict):
            logger.error("Error: user_id and a valid body_state dictionary are required.")
            return False

        # Generate the timestamp at the moment of execution for accuracy.
        current_time_utc = datetime.now(timezone.utc)
        local_timestamp = datetime.fromisoformat(local_timestamp_str).isoformat() if local_timestamp_str else current_time_utc.isoformat()
        health_score = calculate_overall_health_score(body_state)

        payload = {
            'user_id': user_id,
            'body_state': body_state,
            'session_id': session_id,
            'health_score': health_score,
            'last_updated_at': local_timestamp,
            'last_updated_at_utc': current_time_utc.isoformat()
        }
        try:
            response = await asyncio.to_thread(
                self.db_client.table(self.TABLE_NAME)\
                .insert(payload)\
                .execute
            )
            if response.data:
                logger.info(f"Successfully stored/updated body state for user {user_id}. {response.data}")
                return True
                
            else:
                error_detail = response.error if response.error else "No data returned from Supabase."
                logger.error(f"Warning/Error storing body state for user {user_id}: {error_detail}")
                return False
        except Exception as e:
            logger.error(f"Exception in store_user_body_state for user {user_id}: {str(e)}")
            return False

    async def get_user_body_state(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves the latest body state and its last update timestamp for a user.

        Args:
            user_id: The ID of the user.

        Returns:
            A dict like {'state': <dict>, 'last_updated_at': <datetime_object>} or None if not found or error.
        """
        if not user_id:
            logger.error("Error: user_id is required.")
            return None
        try:
            if self.redis_cli.get(f"user:{user_id}:body_state"):
                return get_snapshot(self.redis_cli, user_id)

            response = await asyncio.to_thread(
                self.db_client.table(self.TABLE_NAME)\
                .select('*')\
                .eq('user_id', user_id)\
                .order('created_at', desc=True)\
                .limit(1)\
                .maybe_single()\
                .execute
            )
                
            return response.data
        except Exception as e:
            logger.error(f"Exception in get_user_body_state for user {user_id}: {str(e)}")
            return None

    async def delete_user_body_state(self, user_id: str) -> bool:
        """
        Deletes the body state for a user.

        Args:
            user_id: The ID of the user.

        Returns:
            True if successful or if no record existed, False on error.
        """
        if not user_id:
            logger.error("Error: user_id is required for deletion.")
            return False
        try:

            response = await asyncio.to_thread(
                self.db_client.table(self.TABLE_NAME)\
                .delete()\
                .eq('user_id', user_id)\
                .execute
            )
            # Delete typically returns data if rows were affected.
            # If no rows matched (e.g., user_id not found), it might not return data but also not an error.
            if response.error:
                logger.error(f"Error deleting body state for user {user_id}: {response.error}")
                return False
            logger.info(f"Successfully deleted body state (or no state existed) for user {user_id}.")
            return True
        except Exception as e:
            logger.error(f"Exception in delete_user_body_state for user {user_id}: {str(e)}")
            return False

    async def initialize_user_body_state(
        self, user_id: str, initial_body_state: Dict[str, Any], current_time_utc: Optional[datetime] = None, local_timestamp_str: Optional[str] = None
    ) -> bool:
        """
        Specifically for creating the very first body state entry for a user.
        This method is a clear, explicit entry point for initialization that
        uses the main `store_user_body_state` method for the actual database write.

        Args:
            user_id: The ID of the user.
            initial_body_state: The initial full JSON body state.

        Returns:
            True if successful, False otherwise.
        """
        if not user_id or not isinstance(initial_body_state, dict):
            logger.error("Error: user_id and a valid initial_body_state dictionary are required for initialization.")
            return False

        try:
            logger.info(f"Initializing body state for user {user_id}. Using store_user_body_state for DB operation.")
            return await self.store_user_body_state(user_id, initial_body_state, 'initial-000', local_timestamp_str)
        except Exception as e:
            logger.error(f"Exception in initialize_user_body_state for user {user_id}: {str(e)}")
            return False
        
    
    def extract_events_from_delta(
        self,
        current_state: Optional[Dict[str, Any]],
        new_body_state: Dict[str, Any],
        offset_hours: int = 0,
        user_intent_label: str = "user_intent",
        default_duration: int = 90,
        default_easing: str = "logRise_expDecay",
    ) -> List[Dict[str, Any]]:
        """
        Build an event for every metric that actually changed *or was missing*
        in the previous snapshot – this lets fresh organs/metrics animate too.
        """
        current_state = current_state or {}      # None → {}
        now_time: int = int(time.time())
        event_start_time = now_time - (offset_hours * 3600) 
        events: List[Dict[str, Any]] = []

        for organ, metrics in new_body_state.items():
            organ_duration = self._ORGAN_REACTION_DURATION_SEC.get(organ, default_duration)
            for metric, new_value in metrics.items():
                old_value = current_state.get(organ, {}).get(metric)
                if old_value == new_value:
                    continue        # no change
                events.append({
                    "type": user_intent_label,
                    "label": f"{organ}_{metric}_change",
                    "startTime": event_start_time,
                    "duration": organ_duration,
                    "target": organ,
                    "metric": metric,
                    "from": old_value,
                    "to": new_value,
                    "easing": default_easing,
                })
        return events
