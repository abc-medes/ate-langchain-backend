from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
import asyncio, redis

from ai_backend.redis.snapshot import get_snapshot
from ai_backend.redis.event_queue import delete_user_keys, update_user_state
from ai_backend.config import REDIS_HOST, REDIS_PORT
from ai_backend.services.auth_service import AuthService
from ai_backend.services.body_simulator_service import BodySimulatorService
from ai_backend.services.insights_service import InsightService
from ai_backend.services.chat_service import ChatService
from ai_backend.routers.chat import get_body_simulator_service, get_redis_client, get_insights_service, get_chat_service

router = APIRouter()

@router.websocket("/ws/body-state")
async def body_state_stream(
    websocket: WebSocket,
    token: str = Query(...), 
    session_id: str = Query(...),
    local_timestamp: str = Query(...),
    redis_cli: redis.Redis = Depends(get_redis_client),
    body_simulator_service: BodySimulatorService = Depends(get_body_simulator_service),
    insights_service: InsightService = Depends(get_insights_service),
    chat_service: ChatService = Depends(get_chat_service),
):
    """Streams the user's body state every 10 s."""
    try:
        user_id = await AuthService.verify_token(f"Bearer {token}")
        await AuthService.verify_user_access(user_id)
        print(f"🔐 User {user_id} authenticated successfully")
    except Exception as e:
        print(f"❌ Authentication failed: {e}")
        await websocket.close(code=4001)
        return

    await websocket.accept()
    print(f"✅ WebSocket accepted for user {user_id}")

    db_fallback_snapshot = None       
    iteration = 0
    try:
        while True:
            iteration += 1
            print(f"🔄 Iteration {iteration} - starting...")
            
            try:
                redis_snapshot = get_snapshot(redis_cli, user_id)
                
                if redis_snapshot is not None:
                    snapshot = redis_snapshot
                    
                    update_user_state(
                        redis_cli,
                        user_id,
                        session_id=session_id,
                        local_timestamp_str=local_timestamp,
                        body_simulator_service=body_simulator_service,
                        insights_service=insights_service,
                        chat_service=chat_service,
                    )
                    db_fallback_snapshot = redis_snapshot  
                else:
                    if db_fallback_snapshot is None:
                        db_fallback_snapshot = await body_simulator_service.get_user_body_state(user_id)
                    snapshot = db_fallback_snapshot

                
                await websocket.send_json(snapshot)
                
                await asyncio.sleep(10)
                
            except Exception as inner_e:
                import traceback
                raise inner_e  # Re-raise to be caught by outer exception handler
                
    except WebSocketDisconnect as e:
        print(f"🔌 WebSocket disconnected: {e}")
    except Exception as e:
        print(f"💥 Unexpected error in main loop: {e}")
        print(f"💥 Error type: {type(e)}")
        import traceback
        print(f"💥 Full traceback: {traceback.format_exc()}")
        await websocket.close(code=1011)