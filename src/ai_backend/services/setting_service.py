from typing import Dict, Any, Optional
from langchain_core.runnables import Runnable
from datetime import datetime, timezone
from supabase import Client

class SettingService:
    def __init__(self, db_client: Client):
        if db_client is None:
            raise ConnectionError("A valid Supabase client was not provided to InsightService.")
        self.db_client = db_client

    async def get_ai_settings(self, user_id: str) -> Dict[str, Any]:
        """
        Fetches AI settings for a user from health_metrics.ai_settings
        """
        try:
            response = self.supabase_client.table('health_metrics')\
                .select('health_metrics')\
                .eq('user_id', user_id)\
                .maybe_single()\
                .execute()
            if not response.data or 'health_metrics' not in response.data:
                return {}
            metrics = response.data['health_metrics'] or {}
            return metrics.get('ai_settings', {}) or {}
        except Exception as e:
            print(f"Error fetching ai_settings for user {user_id}: {str(e)}")
            return {}

    async def update_ai_settings(self, user_id: str, new_settings: Dict[str, Any]) -> None:
        """
        Merge and persist AI settings under health_metrics.ai_settings
        """
        try:
            response = self.supabase_client.table('health_metrics')\
                .select('health_metrics')\
                .eq('user_id', user_id)\
                .maybe_single()\
                .execute()

            current_metrics = response.data['health_metrics'] if response and response.data and response.data.get('health_metrics') else {
                "user_input_data": {},
                "auto_detected_data": {},
                "environmental_data": {},
                "body_simulator_data": {
                    "state": {},
                    "last_updated_at": None
                }
            }

            if 'ai_settings' not in current_metrics or not isinstance(current_metrics['ai_settings'], dict):
                current_metrics['ai_settings'] = {}

            # Shallow merge new settings
            current_metrics['ai_settings'].update({k: v for k, v in (new_settings or {}).items() if v is not None})

            self.supabase_client.table('health_metrics')\
                .update({
                    'health_metrics': current_metrics,
                    'updated_at': datetime.now(timezone.utc).isoformat()
                })\
                .eq('user_id', user_id)\
                .execute()

        except Exception as e:
            print(f"Error updating ai_settings for user {user_id}: {str(e)}")