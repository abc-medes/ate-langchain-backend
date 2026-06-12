from typing import Dict, Any, Optional
from datetime import datetime, timezone
from supabase import Client
import logging

logger = logging.getLogger(__name__)

class SettingService:
    def __init__(self, db_client: Client):
        self.db_client = db_client

    async def _get_preferences(self, user_id: str) -> Dict[str, Any]:
        try:            
            response = self.db_client.table('profiles')\
                .select('preferences')\
                .eq('id', user_id)\
                .maybe_single()\
                .execute()
            
            prefs = (response.data or {}).get('preferences') if response and response.data else None
            return prefs or {}
        except Exception as e:
            logger.error(f"Error fetching preferences for user {user_id}: {str(e)}")
            return {}

    async def get_ai_settings(self, user_id: str) -> Dict[str, Any]:
        try:
            prefs = await self._get_preferences(user_id)
            return prefs.get('ai_settings', {}) or {}
        except Exception as e:
            logger.error(f"Error fetching ai_settings for user {user_id}: {str(e)}")
            return {}

    async def update_ai_settings(self, user_id: str, new_settings: Dict[str, Any],) -> None:
        try:       
            prefs = await self._get_preferences(user_id)
                        
            if 'ai_settings' not in prefs or not isinstance(prefs['ai_settings'], dict):
                prefs['ai_settings'] = {}
            
            prefs['ai_settings'].update({k: v for k, v in (new_settings or {}).items() if v is not None})
                        
            response = self.db_client.table('profiles')\
                .update({'preferences': prefs})\
                .eq('id', user_id)\
                .execute()
            
            return prefs['ai_settings']              
        except Exception as e:
            logger.error(f"Error updating ai_settings for user {user_id}: {str(e)}")
            logger.error(f"DEBUG: Full error details: {e}")