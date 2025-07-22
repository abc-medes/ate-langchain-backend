# src/ai_backend/routers/chat.py

import asyncio

from langsmith import Client
import redis
from supabase import create_client
from ai_backend.config import REDIS_HOST, REDIS_PORT, SUPABASE_PRIVATE_KEY, SUPABASE_URL
from ai_backend.models.chat_model import ChatMessageDTO
from ai_backend.redis.event_queue import update_user_state
from ai_backend.redis.snapshot import get_snapshot, set_snapshot
from ai_backend.services.auth_service import AuthService
from ai_backend.services.body_profile_service import BodyProfileService
from ai_backend.services.body_simulator_service import BodySimulatorService
from ai_backend.services.chat_service import ChatService
from ai_backend.services.llm_service import LLMService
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


def get_llm_service() -> LLMService:
    """Dependency to get the singleton LLMService instance."""
    return llm_service_singleton

def get_chat_service() -> ChatService:
    """Dependency to get the singleton ChatService instance."""
    return chat_service_singleton

def get_body_simulator_service() -> BodySimulatorService:
    """Dependency to get the singleton BodySimulatorService instance."""
    return body_simulator_service_singleton

@router.post("/generate/chat-reply")
async def generate_health_chat(
    request: ChatMessageDTO,
    user_id: str = Depends(AuthService.verify_token),
    redis_cli: redis.Redis = Depends(get_redis_client),
    llm_service_instance: LLMService = Depends(get_llm_service),
):
    """Generate contextual health response using OpenAI LLM."""
    try:
        await AuthService.verify_user_access(user_id)

        msg = request.message
        print("msg", msg)
        sanitized_user_input = ChatUtils.sanitize_user_input(msg)
        local_ts = request.local_timestamp_str

        # 1️⃣  분류
        classification = await llm_service_instance.classify_user_input(msg)

        print("classification", classification)

        # 2️⃣  스트리밍 응답
        # stream = llm_service_instance.generate_contextual_health_response(
        #     user_id=user_id,
        #     user_input=sanitized_user_input,
        #     local_timestamp_str=local_ts,
        # )
        mock_stream = [
            "Hello, how are you?",
            "I'm doing great, thank you!",
            "What's your name?",
            "My name is John.",
            "Nice to meet you, John.",
        ]

        # 3️⃣  바디-시뮬레이터 업데이트 (백그라운드)
        # asyncio.create_task(
        #     llm_service_instance.generate_body_simulator_update(
        #         user_id=user_id,
        #         user_input=sanitized_user_input,
        #         redis_cli=redis_cli,
        #         local_timestamp_str=local_ts,
        #         type=classification.get("type"),
        #     )
        # )

        return StreamingResponse(mock_stream, media_type="text/plain")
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
    
@router.post("/generate/memory")
async def generate_memory_chat(
    request: ChatMessageDTO,
    user_id: str = Depends(AuthService.verify_token)
):
    """Generate memory response using OpenAI LLM."""
    try:
        await AuthService.verify_user_access(user_id)
        
        # response = await LLMService.generate_memory_response(
        #     prompt=request.message,
        #     user_id=user_id,
        #     ai_prompt=request.ai_prompt
        # )
        return {"response": "response"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/get/body-state")
async def get_body_state(
    user_id: str = Depends(AuthService.verify_token),
    redis_cli: redis.Redis = Depends(get_redis_client),
    body_sim_service: BodySimulatorService = Depends(get_body_simulator_service),
):
    """Return the up-to-date body state for the authenticated user."""
    try:
        # Authorisation
        await AuthService.verify_user_access(user_id)

        # 1️⃣ Progress all active events for this user (does NOT hit DB)
        update_user_state(
            redis_cli,
            user_id,
            body_simulator_service=body_sim_service,
            persist_to_db=False,
        )

        # 2️⃣ Fetch snapshot from Redis
        snapshot = get_snapshot(redis_cli, user_id)
        print("snapshot from reids", snapshot)

        # 3️⃣ Fallback: load from DB, then warm Redis
        if snapshot is None:
            db_row = await body_sim_service.get_user_body_state(user_id, redis_cli)
            snapshot = db_row
            print("snapshot from db", snapshot)
            if snapshot:
                set_snapshot(redis_cli, user_id, snapshot)

        return {"body_state": snapshot or {}}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    



@router.post("/generate/rag/food-data")
async def generate_rag_chat(request: ChatMessageDTO):
    """Retrieves food data from Supabase or generates and stores new data if missing."""
    response = LLMService.generate_rag_food_response(request.message)
    return {"response": response}

