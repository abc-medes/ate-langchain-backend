import datetime
import json
import asyncio
from typing import Dict, Any, Optional, List
from langchain_openai import ChatOpenAI
from supabase import Client
from datetime import datetime, timezone
from langchain_core.output_parsers import JsonOutputParser

from ai_backend.config import OPENAI_API_KEY
from ai_backend.prompts.insights_generator import INSIGHT_GENERATOR_PROMPT_TEMPLATE
import logging

logger = logging.getLogger(__name__)

class InsightService:
    """
    Service for generating and managing health insights based on body simulation data.
    """
    
    TABLE_NAME = "personal_insights"
    
    def __init__(self, db_client: Client):
        if db_client is None:
            raise ConnectionError("A valid Supabase client was not provided to InsightService.")
        self.db_client = db_client
        self.non_streaming_llm = ChatOpenAI(
            model_name="gpt-5-nano", 
            api_key=OPENAI_API_KEY, streaming=False,
        )
      
    
        # -- 🆕  Insights Generator LLM + 체인 ----------------------------------
        self.insights_generator_parser = JsonOutputParser()
        self.insights_generator_runnable = (
            INSIGHT_GENERATOR_PROMPT_TEMPLATE
            | self.non_streaming_llm
            | self.insights_generator_parser
        )
        self.insights_service: Optional[InsightService] = None 
        # ------------------------------------------------------------------


    async def generate_insights(
        self, 
        user_id: str, 
        body_state: Dict[str, Any],
        health_metrics: Dict[str, Any],
        language: str = "en",
    ) -> Optional[List[Dict[str, Any]]]:
        try:
            current_insights = await self.get_current_insights(user_id)

            prompt_data = {
                "body_state_json": json.dumps(body_state, indent=2),
                "current_insights_json": json.dumps(current_insights, indent=2),
                "health_metrics_json": json.dumps(health_metrics, indent=2),
                "language": language,
            }

            # LLM invoke
            llm_response = await self.insights_generator_runnable.ainvoke(prompt_data)

            if isinstance(llm_response, str):
                try:
                    parsed_response = json.loads(llm_response)
                except json.JSONDecodeError as e:
                    logger.error(f"[Insights] JSON decode error: {e}")
                    return None
            elif isinstance(llm_response, dict):
                parsed_response = llm_response
            else:
                logger.info(f"[Insights] Unexpected LLM response type: {type(llm_response)}")
                return None

            insights = parsed_response.get("insights", [])

            if insights:
                # Sanitize priority values
                for it in insights:
                    try:
                        it["priority"] = max(1, min(int(it.get("priority", 3)), 5))
                    except Exception:
                        it["priority"] = 3
                ok = await self.store_insights(user_id, insights, body_state)
                if not ok:
                    logger.error(f"[Insights] Failed to store insights for user {user_id}")
                return insights

            return None

        except Exception as e:
            logger.error(f"[Insights] Error generating insights for user {user_id}: {e}")
            return None
    
    async def get_current_insights(self, user_id: str) -> List[Dict[str, Any]]:
        """
        Get the most recent insights for a user. Return [] when none exist.
        """
        try:
            resp = await asyncio.to_thread(
                lambda: (
                    self.db_client
                    .table(self.TABLE_NAME)
                    .select('insights')
                    .eq('user_id', user_id)
                    .order('created_at', desc=True)
                    .limit(1)
                    .maybe_single()
                    .execute()
                )
            )
            if not resp or getattr(resp, "data", None) is None:
                return []
            data = resp.data
            if isinstance(data, dict) and "insights" in data and isinstance(data["insights"], list):
                return data["insights"]
            return []
        except Exception as e:
            logger.error(f"Error getting current insights for user {user_id}: {e}")
            return []
    
    async def store_insights(
        self,
        user_id: str,
        insights: List[Dict[str, Any]],
        body_state: Dict[str, Any]
    ) -> bool:
        try:
            # Build payload WITHOUT datetimes; let DB defaults (NOW()) handle timestamps
            payload = {
                "user_id": user_id,
                "insights": insights,               # plain dicts/lists only
                "body_state_snapshot": body_state,  # plain dicts only
            }

            ts = datetime.now(timezone.utc).isoformat()
            payload["created_at"] = ts
            payload["updated_at"] = ts

            resp = await asyncio.to_thread(
                lambda: (
                    self.db_client
                    .table(self.TABLE_NAME)  # "personal_insights"
                    .insert(payload)
                    .execute()
                )
            )

            if getattr(resp, "data", None):
                return True

            logger.info(f"[Insights] Store returned empty data for user {user_id}")
            return False

        except Exception as e:
            logger.error(f"Error storing insights for user {user_id}: {e}")
            return False