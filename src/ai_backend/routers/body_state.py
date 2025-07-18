from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
import asyncio, redis

from ai_backend.redis.snapshot import get_snapshot, set_snapshot
from ai_backend.redis.event_queue import update_user_state
from ai_backend.config import REDIS_HOST, REDIS_PORT
from ai_backend.services.auth_service import AuthService
from ai_backend.services.body_simulator_service import BodySimulatorService

# ------- shared singletons / DI helpers -------------------------------
redis_client_singleton = redis.Redis(
    host=REDIS_HOST,
    port=int(REDIS_PORT),
    decode_responses=True,
    health_check_interval=30,
)
def get_redis_client() -> redis.Redis:
    return redis_client_singleton

# BodySimulatorService singleton can be imported from chat.py,
# or you create it here the same way; just stay consistent.
from ai_backend.routers.chat import get_body_simulator_service   # reuse

# ----------------------------------------------------------------------
router = APIRouter()

@router.websocket("/ws/body-state")
async def body_state_stream(
    websocket: WebSocket,
    token: str = Query(...),  # JWT passed as ?token=
    redis_cli: redis.Redis = Depends(get_redis_client),
    body_sim_service: BodySimulatorService = Depends(get_body_simulator_service),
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
                body_simulator_service=body_sim_service,
                persist_to_db=False,
            )
            snapshot = get_snapshot(redis_cli, user_id)
            if not snapshot:
                db_row = await body_sim_service.get_user_body_state(user_id)
                snapshot = db_row.get("state") if isinstance(db_row, dict) else {}
                if snapshot:
                    set_snapshot(redis_cli, user_id, snapshot)

            await websocket.send_json(snapshot or {})
            await asyncio.sleep(10)
    except WebSocketDisconnect:
        pass
    except Exception:
        await websocket.close(code=1011)