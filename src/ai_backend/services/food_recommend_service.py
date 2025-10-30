import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.output_parsers import JsonOutputParser
from langchain_openai import ChatOpenAI
from supabase import Client

from ai_backend.config import OPENAI_API_KEY
from ai_backend.prompts.food_product_recommender import FOOD_PRODUCT_RECOMMENDER_PROMPT_TEMPLATE


class FoodRecommendService:
    """
    Generate product-level food recommendations (for affiliate merchandising).
    """

    TABLE_NAME = "food_product_recommendations"

    def __init__(self, db_client: Client):
        if db_client is None:
            raise ConnectionError("A valid Supabase client was not provided to FoodRecommendService.")
        self.db_client = db_client

        self.non_streaming_llm = ChatOpenAI(
            model_name="gpt-5",
            temperature=0.5,
            api_key=OPENAI_API_KEY,
            streaming=False,
        )

        self.product_rec_parser = JsonOutputParser()
        self.product_rec_runnable = (
            FOOD_PRODUCT_RECOMMENDER_PROMPT_TEMPLATE
            | self.non_streaming_llm
            | self.product_rec_parser
        )

    async def generate_recommendations(
        self,
        user_id: str,
        body_state: Dict[str, Any],
        health_metrics: Dict[str, Any],
        shopping_context: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None,
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Invoke LLM to generate product recommendations and persist them.
        """
        try:
            previous = await self.get_current_recommendations(user_id)

            prompt_payload = {
                "body_state_json": json.dumps(body_state, indent=2, ensure_ascii=False),
                "health_metrics_json": json.dumps(health_metrics, indent=2, ensure_ascii=False),
                "shopping_context_json": json.dumps(shopping_context or {}, indent=2, ensure_ascii=False),
                "previous_recommendations_json": json.dumps(previous or [], indent=2, ensure_ascii=False),
            }

            llm_response = await self.product_rec_runnable.ainvoke(prompt_payload)

            parsed_response = await self._ensure_dict(llm_response)
            if parsed_response is None:
                return None

            raw_recommendations, metadata = self._extract_recommendations(parsed_response)
            if not raw_recommendations:
                return None

            normalized = self._normalize_recommendations(raw_recommendations, limit)
            if not normalized:
                return None

            stored = await self.store_recommendations(
                user_id=user_id,
                recommendations=normalized,
                shopping_context=shopping_context,
                metadata=metadata,
            )
            if not stored:
                print(f"[FoodProductRecommendations] Failed to store recs for user {user_id}")

            return normalized

        except Exception as exc:
            print(f"[FoodProductRecommendations] Error generating recs for user {user_id}: {exc}")
            return None

    async def get_current_recommendations(self, user_id: str) -> List[Dict[str, Any]]:
        """
        Return the latest saved product recommendations for the user.
        """
        try:
            resp = await asyncio.to_thread(
                lambda: (
                    self.db_client
                    .table(self.TABLE_NAME)
                    .select("recommendations")
                    .eq("user_id", user_id)
                    .order("created_at", desc=True)
                    .limit(1)
                    .maybe_single()
                    .execute()
                )
            )

            if not resp or getattr(resp, "data", None) is None:
                return []

            data = resp.data
            recommendations = data.get("recommendations")
            if isinstance(recommendations, list):
                return recommendations
            return []
        except Exception as exc:
            print(f"[FoodProductRecommendations] Error fetching recs for user {user_id}: {exc}")
            return []

    async def store_recommendations(
        self,
        user_id: str,
        recommendations: List[Dict[str, Any]],
        shopping_context: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Persist recommendations with context snapshots.
        """
        try:
            payload = {
                "user_id": user_id,
                "recommendations": recommendations,
                "shopping_context_snapshot": self._safe_json_copy(shopping_context or {}),
            }

            if metadata:
                payload["metadata"] = self._safe_json_copy(metadata)

            timestamp = datetime.now(timezone.utc).isoformat()
            payload["created_at"] = timestamp
            payload["updated_at"] = timestamp

            resp = await asyncio.to_thread(
                lambda: (
                    self.db_client
                    .table(self.TABLE_NAME)
                    .insert(payload)
                    .execute()
                )
            )

            return bool(getattr(resp, "data", None))
        except Exception as exc:
            print(f"[FoodProductRecommendations] Error storing recs for user {user_id}: {exc}")
            return False

    async def _ensure_dict(self, llm_response: Any) -> Optional[Dict[str, Any]]:
        """
        Normalize LLM responses into a dictionary.
        """
        if isinstance(llm_response, dict):
            return llm_response
        if isinstance(llm_response, str):
            try:
                return json.loads(llm_response)
            except json.JSONDecodeError as exc:
                print(f"[FoodProductRecommendations] JSON decode error: {exc}")
        else:
            print(f"[FoodProductRecommendations] Unexpected LLM response type: {type(llm_response)}")
        return None

    def _extract_recommendations(self, parsed_response: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Pull recommendation entries plus metadata.
        """
        recs = parsed_response.get("recommendations") or parsed_response.get("products") or []
        metadata = parsed_response.get("metadata") if isinstance(parsed_response.get("metadata"), dict) else {}
        return (recs if isinstance(recs, list) else []), metadata

    def _normalize_recommendations(
        self,
        recommendations: List[Dict[str, Any]],
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Ensure each product entry has the required fields in the expected types.
        """
        normalized: List[Dict[str, Any]] = []

        for entry in recommendations:
            if not isinstance(entry, dict):
                continue

            item = dict(entry)
            item["product_name"] = (
                item.get("product_name")
                or item.get("title")
                or item.get("name")
                or "추천 상품"
            )

            item["category"] = item.get("category") or item.get("product_category") or "general"

            priority = item.get("priority", 3)
            try:
                priority = int(priority)
            except (TypeError, ValueError):
                priority = 3
            item["priority"] = max(1, min(priority, 5))

            for field in ["key_benefits", "search_keywords", "recommended_use_cases"]:
                if field in item:
                    if isinstance(item[field], str):
                        item[field] = [kw.strip() for kw in item[field].split(",") if kw.strip()]
                    elif not isinstance(item[field], list):
                        item[field] = []
                else:
                    item[field] = []

            if "affiliate_url" in item and not isinstance(item["affiliate_url"], str):
                item["affiliate_url"] = None

            normalized.append(item)

            if limit and len(normalized) >= limit:
                break

        return normalized

    def _safe_json_copy(self, value: Any) -> Any:
        """
        Ensure payload values are JSON-safe.
        """
        try:
            return json.loads(json.dumps(value, default=str))
        except TypeError:
            return value