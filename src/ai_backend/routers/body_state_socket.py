from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
import asyncio, redis

from ai_backend.redis.snapshot import get_snapshot, set_snapshot
from ai_backend.redis.event_queue import delete_user_keys, update_user_state
from ai_backend.config import REDIS_HOST, REDIS_PORT
from ai_backend.services.auth_service import AuthService
from ai_backend.services.body_simulator_service import BodySimulatorService
from ai_backend.routers.chat import get_body_simulator_service, get_redis_client   # reuse

router = APIRouter()

@router.websocket("/ws/body-state")
async def body_state_stream(
    websocket: WebSocket,
    token: str = Query(...),  # JWT passed as ?token=
    redis_cli: redis.Redis = Depends(get_redis_client),
    body_simulator_service: BodySimulatorService = Depends(get_body_simulator_service),
):
    """Streams the user’s body state every 10 s."""
    try:
        user_id = await AuthService.verify_token(f"Bearer {token}")
        await AuthService.verify_user_access(user_id)
    except Exception:
        await websocket.close(code=4001)
        return

    await websocket.accept()
    try:
        while True:
            update_user_state(
                redis_cli,
                user_id,
                body_simulator_service=body_simulator_service,
                persist_to_db=False,
            )
            snapshot = get_snapshot(redis_cli, user_id)
            print("snapshot from redis", snapshot)
            if not snapshot:
                snapshot = await body_simulator_service.get_user_body_state(user_id)
                set_snapshot(redis_cli, user_id, snapshot)

            await websocket.send_json(snapshot or {})
            await asyncio.sleep(10)
    except WebSocketDisconnect:
        pass
    except Exception:
        await websocket.close(code=1011)