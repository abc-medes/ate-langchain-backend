import asyncio
import time
import json
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from supabase import Client

class BodySimulatorService:
    """
    Service for managing user body state snapshots in the database.
    Handles CRUD operations for the 'user_body_state_snapshots' table.
    """

    TABLE_NAME = "user_body_state_snapshots"

    def __init__(self, db_client: Client):
        if db_client is None:
            raise ConnectionError("A valid Supabase client was not provided to BodySimulatorService.")
        self.db_client = db_client

    async def store_user_body_state(
        self, user_id: str, body_state: Dict[str, Any], current_time_utc: Optional[datetime] = None, local_timestamp_str: Optional[str] = None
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
            print("Error: user_id and a valid body_state dictionary are required.")
            return False

        # Generate the timestamp at the moment of execution for accuracy.
        current_time_utc = datetime.now(timezone.utc)
        local_timestamp = datetime.fromisoformat(local_timestamp_str).isoformat() if local_timestamp_str else current_time_utc.isoformat()

        payload = {
            'user_id': user_id,
            'body_state': body_state,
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
                print(f"Successfully stored/updated body state for user {user_id}.")
                return True
            else:
                error_detail = response.error if response.error else "No data returned from Supabase."
                print(f"Warning/Error storing body state for user {user_id}: {error_detail}")
                return False
        except Exception as e:
            print(f"Exception in store_user_body_state for user {user_id}: {str(e)}")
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
            print("Error: user_id is required.")
            return None
        try:
            response = await asyncio.to_thread(
                self.db_client.table(self.TABLE_NAME)\
                .select('body_state, last_updated_at')\
                .eq('user_id', user_id)\
                .maybe_single()\
                .execute
            )

            if response.data:
                # Ensure last_updated_at is parsed correctly and is timezone-aware
                last_updated_at_str = response.data['last_updated_at']
                last_updated_at_dt = datetime.fromisoformat(last_updated_at_str.replace('Z', '+00:00'))
                if last_updated_at_dt.tzinfo is None:
                    last_updated_at_dt = last_updated_at_dt.replace(tzinfo=timezone.utc)
                
                return {
                    'state': response.data['body_state'],
                    'last_updated_at': last_updated_at_dt
                }
            # It's normal for a user to not have a state yet, so only print warning if there was an actual error
            if response.error:
                 print(f"Error retrieving body state for user {user_id}: {response.error}")
            else:
                 print(f"No body state found for user {user_id} in {self.TABLE_NAME}.")
            return None
        except Exception as e:
            print(f"Exception in get_user_body_state for user {user_id}: {str(e)}")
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
            print("Error: user_id is required for deletion.")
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
                print(f"Error deleting body state for user {user_id}: {response.error}")
                return False
            print(f"Successfully deleted body state (or no state existed) for user {user_id}.")
            return True
        except Exception as e:
            print(f"Exception in delete_user_body_state for user {user_id}: {str(e)}")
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
            print("Error: user_id and a valid initial_body_state dictionary are required for initialization.")
            return False

        try:
            print(f"Initializing body state for user {user_id}. Using store_user_body_state for DB operation.")
            # We call `store_user_body_state` which now handles its own timestamp.
            return await self.store_user_body_state(user_id, initial_body_state, current_time_utc, local_timestamp_str)
        except Exception as e:
            print(f"Exception in initialize_user_body_state for user {user_id}: {str(e)}")
            return False
    
    def extract_events_from_delta(
        current_state: dict,
        new_state: dict,
        user_intent_label: str = "user_intent",
        default_duration: int = 90,
        default_easing: str = "logRise_expDecay"
    ):
        """
        For every changed field, yield an event dict.
        """
        now_time = int(time.time())
        events = []

        for organ, metrics in new_state.items():
            if organ not in current_state:
                continue
            for metric, new_value in metrics.items():
                old_value = current_state[organ].get(metric)
                if old_value is None or old_value == new_value:
                    continue  # skip unchanged or missing
                event = {
                    "type": user_intent_label,
                    "label": f"{organ}_{metric}_change",
                    "startTime": now_time,
                    "duration": default_duration,
                    "target": organ,
                    "metric": metric,
                    "from": old_value,
                    "to": new_value,
                }
                events.append(event)
        return events
