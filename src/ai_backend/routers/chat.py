# src/ai_backend/routers/chat.py

import asyncio
import time

import redis
from fastapi import Body
from supabase import create_client, Client
from ai_backend.config import SUPABASE_PRIVATE_KEY, SUPABASE_URL, REDIS_URL, REDIS_HOST, REDIS_PORT
from ai_backend.models.chat_model import ChatMessage
from ai_backend.services.auth_service import AuthService
from ai_backend.services.body_profile_service import BodyProfileService
from ai_backend.services.body_simulator_service import BodySimulatorService
from ai_backend.services.chat_service import ChatService
from ai_backend.services.product_recommend_service import ProductRecommendService
from ai_backend.services.llm_service import LLMService
from ai_backend.services.insights_service import InsightService
from ai_backend.services.question_catalog_service import QuestionCatalogService
from ai_backend.services.setting_service import SettingService
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends, HTTPException, Header
from typing import Optional

from ai_backend.services.user_question_binding_service import UserQuestionBindingService
from ai_backend.utils.chat_utils import ChatUtils
import logging

logger = logging.getLogger(__name__)

router = APIRouter()
supabase_client_singleton = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)
supabase_client_singleton.postgrest.auth(SUPABASE_PRIVATE_KEY)

try:
    # prod
    redis_client_singleton = redis.from_url(
            REDIS_URL,
            decode_responses=True,
            health_check_interval=30
    )
    # local
    # redis_client_singleton = redis.Redis(
    #     host=REDIS_HOST,
    #     port=int(REDIS_PORT),
    #     decode_responses=True,     
    #     health_check_interval=30   
    # )
    redis_client_singleton.ping()
except Exception as e:
    logger.error(f"FATAL: Could not initialize redis client. {e}")
    redis_client_singleton = None


def get_redis_client() -> redis.Redis:
    """Dependency to get the shared Redis client."""
    return redis_client_singleton

def get_llm_service() -> LLMService:
    return llm_service_singleton

def get_body_simulator_service() -> BodySimulatorService:
    return body_simulator_service_singleton

def get_profile_service() -> BodyProfileService:
    return profile_service_singleton

def get_chat_service() -> ChatService:
    return chat_service_singleton

def get_setting_service() -> SettingService:
    return setting_service_singleton

def get_insight_service() -> InsightService:
    return insight_service_singleton

def get_product_recommend_service() -> ProductRecommendService:
    return product_recommend_service_singleton

body_simulator_service_singleton = BodySimulatorService(db_client=supabase_client_singleton, redis_cli=redis_client_singleton)
profile_service_singleton = BodyProfileService(db_client=supabase_client_singleton)
chat_service_singleton = ChatService(db_client=supabase_client_singleton)
setting_service_singleton = SettingService(db_client=supabase_client_singleton)
insight_service_singleton = InsightService(db_client=supabase_client_singleton)
product_recommend_service_singleton = ProductRecommendService(db_client=supabase_client_singleton)
question_catalog_service_singleton = QuestionCatalogService(db_client=supabase_client_singleton)
user_question_binding_service_singleton = UserQuestionBindingService(db_client=supabase_client_singleton)
llm_service_singleton = LLMService(
    body_simulator_service=body_simulator_service_singleton,
    chat_service=chat_service_singleton,
    profile_service=profile_service_singleton,
    setting_service=setting_service_singleton,
    insights_service=insight_service_singleton,
    product_recommend_service=product_recommend_service_singleton,
    question_catalog_service=question_catalog_service_singleton,
    user_question_binding_service=user_question_binding_service_singleton
)


def purge_user_data(user_id: str) -> None:
    """Delete user-related rows from all dependent tables before removing auth user."""
    deletion_plan = [
        ("chat_history", "user_id"),
        ("chat_rooms", "user_id"),
        ("health_metrics", "user_id"),
        ("personal_insights", "user_id"),
        ("product_recommendations", "user_id"),
        ("user_body_baseline_recovery", "user_id"),
        ("user_body_state_snapshots", "user_id"),
        ("user_question_bindings", "user_id"),
        ("profiles", "id"),
    ]

    for table, column in deletion_plan:
        try: 
            supabase_client_singleton.table(table).delete().eq(column, user_id).execute()
        except Exception as e:
            logger.error(f"[delete_account] warning: failed to delete from {table}: {e}")

@router.post("/generate/chat-reply")
async def generate_health_chat(
    request: ChatMessage,
    user_id: str = Depends(AuthService.verify_token),
    redis_cli: redis.Redis = Depends(get_redis_client),
    accept_language: Optional[str] = Header(default=None, alias="Accept-Language"),
):
    """Generate contextual health response using OpenAI LLM."""
    try:
        await AuthService.verify_user_access(user_id)
        # 1️⃣  분류
        classification = await llm_service_singleton.classify_user_input(
            request.message,
            language=(accept_language or "en"),
        )

        # 2️⃣  스트리밍 응답
        async def response_stream():
            try:
                async for chunk in llm_service_singleton.generate_contextual_health_response(
                    user_id=user_id,
                    request=request,
                    classification=classification,
                    language=(accept_language or "en"),
                ):
                    yield chunk
            finally:
                asyncio.create_task(
                    llm_service_singleton.generate_body_simulator_update(
                        user_id=user_id,
                        request=request,
                        redis_cli=redis_cli,
                        classification=classification,
                        language=(accept_language or "en"),
                    )
                )
                asyncio.create_task(
                    llm_service_singleton.process_input_for_long_term_memory(
                        user_id=user_id,
                        user_input=request.message,
                        local_timestamp_str=request.client_local_timestamp_iso,
                    )
                )

        return StreamingResponse(response_stream(), media_type="text/plain")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

    
@router.post("/initialize/body-simulator")
async def initialize_body_simulator(
    user_id: str = Depends(AuthService.verify_token),
    local_timestamp_str: Optional[str] = None,
    accept_language: Optional[str] = Header(default=None, alias="Accept-Language"),
):
    """
    Initializes the body simulator state for a user after onboarding.
    This endpoint should be called once when the user submits their initial profile data.
    """
    try:
        await AuthService.verify_user_access(user_id)

        initial_state = await llm_service_singleton.initialize_body_simulator_for_user(
            user_id=user_id,
            local_timestamp_str=local_timestamp_str,
            language=(accept_language or "en"),
        )

        if initial_state:
            return {"status": "success", "message": "Body simulator initialized successfully.", "initial_state": initial_state}
        else:
            raise HTTPException(status_code=500, detail="Failed to initialize body simulator.")

    except Exception as e:
        logger.error(f"Error in initialize_body_simulator endpoint for user {user_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="An unexpected error occurred.")
    
@router.post("/memory/process")
async def process_settings_or_memory(
    request: ChatMessage,
    user_id: str = Depends(AuthService.verify_token),
    accept_language: Optional[str] = Header(default=None, alias="Accept-Language"),
):
    """
    Process user input for either AI settings updates or long-term memory extraction.
    """
    try:
        await AuthService.verify_user_access(user_id)
        
        result = await llm_service_singleton.process_user_settings_or_memory(
            user_id=user_id,
            user_input=request.message,
            local_timestamp_str=request.client_local_timestamp_iso,
            language=(accept_language or "en"),
        )
        return {"status": "success", "result": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/create/tracking-questions")
async def create_tracking_questions(
    language: str = Body(None),
    max_questions: str = Body("2"),
    options_per_question: str = Body("3"),
    goal_focus: str = Body("general"),
    user_id: str = Depends(AuthService.verify_token),
    accept_language: Optional[str] = Header(default=None, alias="Accept-Language"),
):
    await AuthService.verify_user_access(user_id)
    # rows = await llm_service_singleton.get_or_generate_tracking_by_tag(
    #     user_id=user_id,
    #     question_tag=question_tag,
    #     language=(language or accept_language or "ko"),
    #     max_questions=max_questions,
    #     options_per_question=options_per_question,  
    #     goal_focus=goal_focus,
    #     session_id=session_id,
    #     related_text=related_text,
    #     prefer_existing=prefer_existing,
    # )
    return []

@router.post("/select/tracking-option")
async def select_tracking_option(
    payload: dict = Body(...),
    user_id: str = Depends(AuthService.verify_token),
    redis_cli: redis.Redis = Depends(get_redis_client),
):
    await AuthService.verify_user_access(user_id)

    applied = None
    applied = await llm_service_singleton.record_tracking_selection_and_reflect(
        user_id=user_id,
        question_id=payload["question_id"],
        question_tag=payload["question_tag"],
        option_id=payload["option_id"],
        selection_key=payload["selection_key"],
        client_local_timestamp_iso=payload.get("client_local_timestamp_iso"),
        session_id=payload.get("session_id"),
        redis_cli=redis_cli,
    )
    return {"status": "ok", "applied_body_state": applied}


@router.delete("/account")
async def delete_account(
    user_id: str = Depends(AuthService.verify_token),
):
    """
    Permanently delete the authenticated user's Supabase Auth account.
    """
    await AuthService.verify_user_access(user_id)
    purge_user_data(user_id)
    await AuthService.delete_user(user_id)
    return {"status": "deleted"}


# @router.post("/generate/rag/product-data")
# async def generate_rag_chat(request: ChatMessage):
#     """Retrieves product data from Supabase or generates and stores new data if missing."""
#     response = LLMService.generate_rag_product_response(request.message)
#     return {"response": response}

