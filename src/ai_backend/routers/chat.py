# src/ai_backend/routers/chat.py

import asyncio

from langsmith import Client
import redis
from supabase import create_client
from ai_backend.config import REDIS_HOST, REDIS_PORT, SUPABASE_PRIVATE_KEY, SUPABASE_URL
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
from fastapi import WebSocket, WebSocketDisconnect

router = APIRouter()

try:
    supabase_client_singleton: Client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)
except Exception as e:
    print(f"FATAL: Could not initialize Supabase client. {e}")
    supabase_client_singleton = None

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

body_simulator_service_singleton = BodySimulatorService(db_client=supabase_client_singleton)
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

class ChatRequest(BaseModel):
    prompt: str
    ai_prompt: Optional[str] = None
    local_timestamp: Optional[str] = None

@router.post("/generate/chat-reply")
async def generate_health_chat(
    request: ChatRequest,
    user_id: str = Depends(AuthService.verify_token),
    llm_service_instance: LLMService = Depends(get_llm_service)
):
    """Generate contextual health response using OpenAI LLM."""
    try:
        await AuthService.verify_user_access(user_id)
                
        streaming_feedback_generator = llm_service_instance.generate_contextual_health_response(
            user_id=user_id,
            user_input=request.prompt,
            local_timestamp_str=request.local_timestamp
        )

        asyncio.create_task(
            llm_service_instance.generate_body_simulator_update(
                user_id=user_id,
                user_input=request.prompt,
                local_timestamp_str=request.local_timestamp
            )
        )
        
        return StreamingResponse(streaming_feedback_generator, media_type="text/plain")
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
    request: ChatRequest,
    user_id: str = Depends(AuthService.verify_token)
):
    """Generate memory response using OpenAI LLM."""
    try:
        await AuthService.verify_user_access(user_id)
        
        response = await LLMService.generate_memory_response(
            prompt=request.prompt,
            user_id=user_id,
            ai_prompt=request.ai_prompt
        )
        return {"response": response}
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

        # 3️⃣ Fallback: load from DB, then warm Redis
        if snapshot is None:
            db_row = await body_sim_service.get_user_body_state(user_id)
            snapshot = db_row.get("state") if isinstance(db_row, dict) else None
            if snapshot:
                set_snapshot(redis_cli, user_id, snapshot)

        return {"body_state": snapshot or {}}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@router.websocket("/ws/body-state")
async def body_state_stream(
    websocket: WebSocket,
    token: str,                                    # pass ?token=... in the ws URL
    redis_cli: redis.Redis = Depends(get_redis_client),
    body_sim_service: BodySimulatorService = Depends(get_body_simulator_service),
):
    """Pushes the user’s body state every 10 s over a WebSocket."""
    # 1️⃣  Auth
    try:
        user_id = AuthService.verify_token(token)      # raises if invalid
        await AuthService.verify_user_access(user_id)
    except Exception as e:
        await websocket.close(code=4001)
        return

    # 2️⃣  Accept the socket
    await websocket.accept()
    try:
        while True:
            # progress active events & update Redis snapshot
            update_user_state(
                redis_cli,
                user_id,
                body_simulator_service=body_sim_service,   # optional DB persist
                persist_to_db=False,
            )

            # fetch snapshot (fall back to DB if empty once)
            snapshot = get_snapshot(redis_cli, user_id)
            if snapshot is None:
                db_row = await body_sim_service.get_user_body_state(user_id)
                snapshot = db_row.get("state") if isinstance(db_row, dict) else {}
                set_snapshot(redis_cli, user_id, snapshot)

            await websocket.send_json(snapshot)
            await asyncio.sleep(10)        # 🔄 every 10 s
    except WebSocketDisconnect:
        # client closed – nothing to do
        pass
    except Exception as e:
        # optional: log, close socket
        await websocket.close(code=1011)


@router.post("/generate/rag/food-data")
async def generate_rag_chat(request: ChatRequest):
    """Retrieves food data from Supabase or generates and stores new data if missing."""
    response = LLMService.generate_rag_food_response(request.prompt)
    return {"response": response}

