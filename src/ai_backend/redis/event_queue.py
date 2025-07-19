from redis import Redis
import json, math, time, asyncio, datetime
from typing import Dict, Any, List
from ai_backend.redis.snapshot import get_snapshot, patch_snapshot

# ----------------------------------------------------------------------
def add_event(redis_cli: Redis, user_id: str, event: Dict[str, Any]) -> None:
    key = f"user:{user_id}:event_queue"
    score = float(event.get("startTime", time.time()))
    redis_cli.zadd(key, {json.dumps(event): score})

# ----------------------------------------------------------------------
def clamp(x: float, min_val: float = 0.0, max_val: float = 1.0) -> float:
    return max(min(x, max_val), min_val)

# TODO later adopt decay with recovery_rate from database.
def interpolate_value(start: float, end: float, progress: float) -> float:
    """Symmetric rise-and-fall curve (parabolic / sine hump)."""
    import math
    return start + (end - start) * math.sin(progress * math.pi)

# ----------------------------------------------------------------------
def get_active_events(redis_cli: Redis, user_id: str, window_seconds: int = 12 * 3600) -> List[Dict[str, Any]]:
    now_ts = int(time.time())
    raw = redis_cli.zrangebyscore(f"user:{user_id}:event_queue", min=now_ts - window_seconds, max=now_ts)
    return [json.loads(e) for e in raw]

def remove_event(redis_cli: Redis, user_id: str, event: Dict[str, Any]) -> None:
    redis_cli.zrem(f"user:{user_id}:event_queue", json.dumps(event))

# ----------------------------------------------------------------------
async def _persist_snapshot(body_service, user_id: str, snapshot: Dict[str, Any]):
    """Async helper to write snapshot to DB via BodySimulatorService."""
    if snapshot:
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        await body_service.store_user_body_state(user_id, snapshot, now_utc)

def update_user_state(
    redis_cli: Redis,
    user_id: str,
    *,
    now_ts: int | None = None,
    body_simulator_service=None,
    persist_to_db: bool = False,
) -> None:
    """
    Replay active events for ONE user and update the JSON snapshot.
    If `persist_to_db=True` and at least one event finishes during this call,
    the snapshot is upserted to Supabase via `body_simulator_service`.
    """
    now_ts = now_ts or int(time.time())
    events = get_active_events(redis_cli, user_id)

    finished_event = False
    for event in events:
        duration = max(float(event.get("duration", 0)), 1.0)
        progress = clamp((now_ts - event["startTime"]) / duration)
        value = interpolate_value(event["from"], event["to"], progress)

        patch_snapshot(redis_cli, user_id, event["target"], event["metric"], value)

        if progress >= 1.0:
            remove_event(redis_cli, user_id, event)
            finished_event = True

    # Persist to DB if requested and something actually completed
    if persist_to_db and finished_event and body_simulator_service is not None:
        snapshot = get_snapshot(redis_cli, user_id)
        if snapshot is not None:
            # Fire-and-forget async write so we don’t block the caller
            asyncio.create_task(_persist_snapshot(body_simulator_service, user_id, snapshot))

# dev --
def delete_user_keys(redis_cli, user_id: str):
    cursor = 0
    pattern = f"user:{user_id}:*"
    while True:
        cursor, keys = redis_cli.scan(cursor=cursor, match=pattern, count=1000)
        if keys:
            redis_cli.delete(*keys)
        if cursor == 0:
            break