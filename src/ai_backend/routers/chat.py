# src/ai_backend/routers/chat.py

import asyncio

from langsmith import Client
import redis
from supabase import create_client
from ai_backend.config import REDIS_HOST, REDIS_PORT, SUPABASE_PRIVATE_KEY, SUPABASE_URL
from ai_backend.models.chat_model import ChatMessage
from ai_backend.redis.event_queue import update_user_state
from ai_backend.redis.snapshot import get_snapshot, set_snapshot
from ai_backend.services.auth_service import AuthService
from ai_backend.services.body_profile_service import BodyProfileService
from ai_backend.services.body_simulator_service import BodySimulatorService
from ai_backend.services.chat_service import ChatService
from ai_backend.services.llm_service import LLMService
from ai_backend.services.insights_service import InsightService
from ai_backend.services.setting_service import SettingService
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional

from ai_backend.utils.chat_utils import ChatUtils

router = APIRouter()

try:
    supabase_client_singleton: Client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)
    redis_client_singleton = redis.Redis(
        host=REDIS_HOST,
        port=int(REDIS_PORT),
        decode_responses=True,      # str in / str out
        health_check_interval=30    # optional
    )
    redis_client_singleton.ping()
except Exception as e:
    print(f"FATAL: Could not initialize Supabase client. {e}")
    supabase_client_singleton = None
    redis_client_singleton = None

try:
    redis_client_singleton = redis.Redis(
        host=REDIS_HOST,
        port=int(REDIS_PORT),
        decode_responses=True,      # str in / str out
        health_check_interval=30    # optional
    )
    redis_client_singleton.ping()
except Exception as e:
    print(f"FATAL: Could not connect to Redis. {e}")
    redis_client_singleton = None

def get_redis_client() -> redis.Redis:
    """Dependency to get the shared Redis client."""
    return redis_client_singleton

body_simulator_service_singleton = BodySimulatorService(db_client=supabase_client_singleton, redis_cli=redis_client_singleton)
profile_service_singleton = BodyProfileService(db_client=supabase_client_singleton)
chat_service_singleton = ChatService(db_client=supabase_client_singleton)
llm_service_singleton = LLMService(body_simulator_service=body_simulator_service_singleton, chat_service=chat_service_singleton, profile_service=profile_service_singleton)
insight_service_singleton = InsightService(db_client=supabase_client_singleton, insights_generator_runnable=llm_service_singleton.insights_generator_runnable)
setting_service_singleton = SettingService(db_client=supabase_client_singleton)

llm_service_singleton.set_insights_service(insight_service_singleton)
llm_service_singleton.set_setting_service(setting_service_singleton)

def get_llm_service() -> LLMService:
    """Dependency to get the singleton LLMService instance."""
    return llm_service_singleton

def get_chat_service() -> ChatService:
    """Dependency to get the singleton ChatService instance."""
    return chat_service_singleton

def get_body_simulator_service() -> BodySimulatorService:
    """Dependency to get the singleton BodySimulatorService instance."""
    return body_simulator_service_singleton

def get_insights_service() -> InsightService:
    """Dependency to get the singleton InsightService instance."""
    return insight_service_singleton

@router.post("/generate/chat-reply")
async def generate_health_chat(
    request: ChatMessage,
    user_id: str = Depends(AuthService.verify_token),
    redis_cli: redis.Redis = Depends(get_redis_client),
    llm_service_instance: LLMService = Depends(get_llm_service),
):
    """Generate contextual health response using OpenAI LLM."""
    try:
        await AuthService.verify_user_access(user_id)
        # 1️⃣  분류
        classification = await llm_service_instance.classify_user_input(request.message)


        # 2️⃣  스트리밍 응답
        stream = llm_service_instance.generate_contextual_health_response(
            user_id=user_id,
            request=request,
            classification=classification,
        )

        # 3️⃣  바디-시뮬레이터 업데이트 (백그라운드)
        asyncio.create_task(
            llm_service_instance.generate_body_simulator_update(
                user_id=user_id,
                request=request,
                redis_cli=redis_cli,
                classification=classification,
            )
        )

        asyncio.create_task(
            llm_service_instance.process_input_for_long_term_memory(
                user_id=user_id,
                user_input=request.message,
                local_timestamp_str=request.client_local_timestamp_iso,
            )
        )

        return StreamingResponse(stream, media_type="text/plain")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

    
@router.post("/initialize/body-simulator")
async def initialize_body_simulator(
    user_id: str = Depends(AuthService.verify_token),
    local_timestamp_str: Optional[str] = None,
    llm_service_instance: LLMService = Depends(get_llm_service)
):
    """
    Initializes the body simulator state for a user after onboarding.
    This endpoint should be called once when the user submits their initial profile data.
    """
    try:
        await AuthService.verify_user_access(user_id)

        initial_state = await llm_service_instance.initialize_body_simulator_for_user(
            user_id=user_id,
            local_timestamp_str=local_timestamp_str
        )

        if initial_state:
            return {"status": "success", "message": "Body simulator initialized successfully.", "initial_state": initial_state}
        else:
            raise HTTPException(status_code=500, detail="Failed to initialize body simulator.")

    except Exception as e:
        print(f"Error in initialize_body_simulator endpoint for user {user_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="An unexpected error occurred.")
    
@router.post("/memory/process")
async def process_settings_or_memory(
    request: ChatMessage,
    user_id: str = Depends(AuthService.verify_token),
    llm_service_instance: LLMService = Depends(get_llm_service),
):
    """
    Process user input for either AI settings updates or long-term memory extraction.
    """
    try:
        await AuthService.verify_user_access(user_id)
        result = await llm_service_instance.process_user_settings_or_memory(
            user_id=user_id,
            user_input=request.message,
            local_timestamp_str=request.client_local_timestamp_iso,
        )
        return {"status": "success", "result": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate/rag/food-data")
async def generate_rag_chat(request: ChatMessage):
    """Retrieves food data from Supabase or generates and stores new data if missing."""
    response = LLMService.generate_rag_food_response(request.message)
    return {"response": response}

