# src/ai_backend/routers/chat.py

import asyncio
from http.client import HTTPException
from ai_backend.services.auth_service import AuthService
from ai_backend.services.chat_service import ChatService
from ai_backend.services.llm_service import LLMService
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Optional

router = APIRouter()

llm_service_singleton = LLMService()

def get_llm_service() -> LLMService:
    """Dependency to get the singleton LLMService instance."""
    return llm_service_singleton

class ChatRequest(BaseModel):
    prompt: str
    ai_prompt: Optional[str] = None

@router.post("/generate/health")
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
            prompt=request.prompt
        )

        asyncio.create_task(
            llm_service_instance.generate_body_simulator_update(
                user_id=user_id,
                user_input=request.prompt
            )
        )
        
        return StreamingResponse(streaming_feedback_generator, media_type="text/plain")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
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
    

# [DEPRECATED] This is no longer used.
@router.post("/create-room")
async def create_chat_room(
    user_id: str = Depends(AuthService.verify_token)
):
    """Create a new chat room for the authenticated user."""
    try:
        await AuthService.verify_user_access(user_id)
        
        chat_room = await ChatService.create_chat_room_for_user(user_id)
        return {"chat_room": chat_room}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/generate/rag/food-data")
async def generate_rag_chat(request: ChatRequest):
    """Retrieves food data from Supabase or generates and stores new data if missing."""
    response = LLMService.generate_rag_food_response(request.prompt)
    return {"response": response}
