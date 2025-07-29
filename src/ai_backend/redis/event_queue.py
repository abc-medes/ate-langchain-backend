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
async def _persist_snapshot(body_service, user_id: str, snapshot: Dict[str, Any], session_id: str,local_timestamp: str):
    """Async helper to write snapshot to DB via BodySimulatorService."""
    if snapshot:
        body_state = snapshot.get("body_state", snapshot)
        await body_service.store_user_body_state(user_id, body_state, session_id, local_timestamp)

# ─────────────────────────────────────────────────────────────
def update_user_state(
    redis_cli: Redis,
    user_id: str,
    *,
    session_id: str,
    local_timestamp_str: str,
    body_simulator_service=None,
    persist_to_db: bool = False,
) -> None:
    """
    • 현재 진행 중인 모든 이벤트를 재생(simulate)해 Redis snapshot을 수정
    • 완료된 이벤트는 삭제
    • 이벤트가 전부 끝났으면 snapshot 을 DB 로 저장하고 Redis 캐시를 제거
    """
    now_ts: int = int(time.time())                                    # epoch seconds
    local_timestamp = local_timestamp_str or datetime.datetime.utcfromtimestamp(now_ts).isoformat()

    events = get_active_events(redis_cli, user_id)

    if not events:
        if persist_to_db and body_simulator_service is not None:
            snapshot = get_snapshot(redis_cli, user_id)
            if snapshot:
                asyncio.create_task(_persist_snapshot(body_simulator_service, user_id, snapshot, session_id, local_timestamp))
        redis_cli.delete(f"user:{user_id}:body_state")
        return

    finished_event = False

    for event in events:
        duration = max(float(event.get("duration", 0.0)), 1.0)
        progress = clamp((now_ts - event["startTime"]) / duration)
        value = interpolate_value(event["from"], event["to"], progress)

        patch_snapshot(redis_cli, user_id, event["target"], event["metric"], value)

        if progress >= 1.0:
            remove_event(redis_cli, user_id, event)
            finished_event = True

    if finished_event and persist_to_db and body_simulator_service is not None:
        snapshot = get_snapshot(redis_cli, user_id)
        if snapshot:
            asyncio.create_task(_persist_snapshot(body_simulator_service, user_id, snapshot, local_timestamp))

    if not get_active_events(redis_cli, user_id):
        redis_cli.delete(f"user:{user_id}:body_state")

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