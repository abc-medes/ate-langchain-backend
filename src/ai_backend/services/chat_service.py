import re
import json
from datetime import datetime, timezone

from langsmith import Client

from ai_backend.prompts.body_simulator import BODY_SIMULATOR_PROMPT_STR
from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import SupabaseVectorStore
from typing import List, Dict, Any, Optional
from ai_backend.models.chat_model import ChatMessageDTO
import logging

logger = logging.getLogger(__name__)

embeddings = OpenAIEmbeddings()

class ChatService:
    def __init__(self, db_client: Client):
        if db_client is None:
            raise ConnectionError("Supabase client is not initialized. Check BodySimulatorService configuration.")
        self.supabase_client = db_client

        self.vectorstore = SupabaseVectorStore(
            client=self.supabase_client,
            embedding=embeddings,
            table_name="food_items", 
            query_name="match_food",
        )

    now = datetime.now(timezone.utc).isoformat()


    def extract_json(self, response_text):
        """Extract JSON content from Markdown-formatted response."""
        match = re.search(r"```json\n([\s\S]+?)\n```", response_text)
        return match.group(1) if match else response_text


    async def get_chat_history_for_session(
        self,
        user_id: str,
        session_id: str,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Retrieve recent chat history for a specific session."""
        if not session_id:
            return await self.get_chat_history(user_id, limit=limit)

        try:
            response = (
                self.supabase_client.table("chat_history")
                .select("*")
                .eq("user_id", user_id)
                .eq("session_id", session_id)
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )
            return response.data or []
        except Exception:
            logger.exception(
                "Error retrieving chat history for user %s session %s", user_id, session_id
            )
            return []

    async def get_chat_history(self, user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
            """Retrieve recent chat history for a user."""
            try:
                response = self.supabase_client.table('chat_history')\
                    .select('*')\
                    .eq('user_id', user_id)\
                    .order('created_at', desc=True)\
                    .limit(limit)\
                    .execute()
                
                return response.data
            except Exception as e:
                logger.error(f"Error retrieving chat history: {str(e)}")
                return []

    async def store_message(self, message_dto: ChatMessageDTO) -> Optional[Dict[str, Any]]:
        """
        Stores a message DTO in the database.
        The DTO should be fully populated before being passed to this method.
        """
        try:
            payload = message_dto.dict(exclude={'id'}, exclude_none=True)
            payload['created_at'] = datetime.now(timezone.utc).isoformat()

            response = self.supabase_client.table("chat_history").insert(payload).execute()

            if response.data:
                return response.data[0]
            return None
        except Exception as e:
            logger.error(f"Error storing message for user {message_dto.user_id}: {str(e)}")
            return None

    @staticmethod
    async def format_chat_history(self, history: List[Dict[str, Any]]) -> str:
            """Format chat history for the LLM prompt."""
            formatted_history = []
            for msg in reversed(history):  # Reverse to get chronological order
                role = "User" if msg['is_user'] else "Assistant"
                formatted_history.append(f"{role}: {msg['message']}")
            
            return "\n".join(formatted_history)

    
    async def store_long_term_health_data(self, user_id: str, data: Dict[str, Any]) -> None:
        """
        Store memorized data in health_metrics table under user_input_data.memorized_data
        """
        try:
            response = self.supabase_client.table('health_metrics')\
                .select('health_metrics')\
                .eq('user_id', user_id)\
                .execute()
            
            current_metrics = response.data[0]['health_metrics'] if response.data and response.data[0].get('health_metrics') else {
                "user_input_data": {},
                "auto_detected_data": {},
                "environmental_data": {},
                "body_simulator_data": { 
                    "state": {},
                    "last_updated_at": None 
                }
            }
            
            if 'user_input_data' not in current_metrics:
                current_metrics['user_input_data'] = {}
                
            if 'memorized_data' not in current_metrics['user_input_data']:
                current_metrics['user_input_data']['memorized_data'] = {}
                
            insights_data = data
            
            for insight in insights_data.get('insights', []):
                insight_type = insight['type']
                if insight_type not in current_metrics['user_input_data']['memorized_data']:
                    current_metrics['user_input_data']['memorized_data'][insight_type] = []
                
                if insight['value'] not in current_metrics['user_input_data']['memorized_data'][insight_type]:
                    current_metrics['user_input_data']['memorized_data'][insight_type].append(insight['value'])
            
            self.supabase_client.table('health_metrics')\
                .update({
                    'health_metrics': current_metrics,
                    'updated_at': ChatService.now
                })\
                .eq('user_id', user_id)\
                .execute()
            
            return current_metrics
                
        except Exception as e:
            logger.error(f"Error storing long_term_health data: {str(e)}")
            logger.info(f"User ID: {user_id}")
            logger.info(f"Original data: {data}")
            logger.info(f"Current metrics: {current_metrics}")

    async def get_memorized_data(self, user_id: str) -> dict:
        """
        Fetches memorized data for a user from the health_metrics table.
        """
        try:
            response = self.supabase_client.table('health_metrics')\
                .select('health_metrics')\
                .eq('user_id', user_id)\
                .maybe_single()\
                .execute()
            
            if not response.data or 'health_metrics' not in response.data:
                return {} 
            return response.data['health_metrics']
        except Exception as e:
            logger.error(f"Error fetching memorized data for user {user_id}: {str(e)}")
            return {} 