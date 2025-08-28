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

class InsightService:
    """
    Service for generating and managing health insights based on body simulation data.
    """
    
    TABLE_NAME = "personal_insights"
    
    def __init__(self, db_client: Client):
        if db_client is None:
            raise ConnectionError("A valid Supabase client was not provided to InsightService.")
        self.db_client = db_client
        self.non_streaming_llm = ChatOpenAI(model_name="gpt-4.1", temperature=0.5, api_key=OPENAI_API_KEY, streaming=False)
      
    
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
        health_metrics: Dict[str, Any]
    ) -> Optional[List[Dict[str, Any]]]:
        try:
            current_insights = await self.get_current_insights(user_id)
            print(f"[Insights] existing_count={len(current_insights)} body_state_keys={list(body_state.keys())[:8]}")

            prompt_data = {
                "body_state_json": json.dumps(body_state, indent=2),
                "current_insights_json": json.dumps(current_insights, indent=2),
                "health_metrics_json": json.dumps(health_metrics, indent=2)
            }

            # — Debug: prompt sizes (helps detect runaway prompts)
            print(f"[Insights][DEBUG] prompt_sizes body={len(prompt_data['body_state_json'])} "
                  f"current={len(prompt_data['current_insights_json'])} "
                  f"metrics={len(prompt_data['health_metrics_json'])}")

            # LLM invoke
            llm_response = await self.insights_generator_runnable.ainvoke(prompt_data)

            # — Debug: raw response
            print(f"[Insights][DEBUG] llm_response_type={type(llm_response)}")
            if isinstance(llm_response, str):
                print(f"[Insights][DEBUG] llm_response_str_preview={llm_response[:800]}...")
                try:
                    parsed_response = json.loads(llm_response)
                except json.JSONDecodeError as e:
                    print(f"[Insights][DEBUG] json_decode_error={e}")
                    return None
            elif isinstance(llm_response, dict):
                print(f"[Insights][DEBUG] llm_response_keys={list(llm_response.keys())}")
                parsed_response = llm_response
            else:
                print(f"[Insights][DEBUG] unexpected_llm_response={llm_response}")
                return None

            # After parsed_response is set and before store:
            try:
                print("[Insights][DEBUG] llm_response_pretty=\n" + json.dumps(parsed_response, ensure_ascii=False, indent=2))
            except Exception as e:
                print(f"[Insights][DEBUG] pretty_dump_error={e}; raw_type={type(parsed_response)} raw={parsed_response}")

            insights = parsed_response.get("insights", [])
            print(f"[Insights] LLM returned insights_count={len(insights)}")

            # Per-item debug to identify the problematic fields (like priority)
            for idx, it in enumerate(insights):
                try:
                    print(f"[Insights][DEBUG] insight[{idx}] "
                          f"priority={it.get('priority')} "
                          f"icon={it.get('icon')} "
                          f"title={it.get('title')} "
                          f"value={it.get('value')}")
                except Exception as e:
                    print(f"[Insights][DEBUG] insight[{idx}] print_error={e} raw={it}")

            if insights:
                # No sanitization: attempt to store as-is (will surface validation issues clearly)
                for it in insights:
                    try:
                        it["priority"] = max(1, min(int(it.get("priority", 3)), 5))
                    except Exception:
                        it["priority"] = 3
                ok = await self.store_insights(user_id, insights, body_state)
                print(f"[Insights] store_insights() {'OK' if ok else 'FAILED'} user={user_id}")
                return insights

            print(f"[Insights] No insights generated user={user_id}")
            return None

        except Exception as e:
            print(f"[Insights] ERROR user={user_id}: {e}")
            return None
        finally:
            print(f"[Insights] generate_insights() END user={user_id}")
    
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
                print(f"[Insights] No previous insights row for user={user_id}")
                return []
            data = resp.data
            if isinstance(data, dict) and "insights" in data and isinstance(data["insights"], list):
                return data["insights"]
            return []
        except Exception as e:
            print(f"Error getting current insights for user {user_id}: {e}")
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
                print(f"[Insights] Stored insights OK user={user_id}")
                return True

            print(f"[Insights] Store returned empty data user={user_id}")
            return False

        except Exception as e:
            print(f"Error storing insights for user {user_id}: {e}")
            return False