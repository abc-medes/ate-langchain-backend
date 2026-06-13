import asyncio
import datetime
import json
import math
import time
from typing import Any, Dict, List

from redis import Redis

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

async def _generate_insights_after_persist(insights_service, chat_service, user_id, snapshot):
    body_state = snapshot.get("body_state", snapshot)
    health_metrics = await chat_service.get_memorized_data(user_id)
    await insights_service.generate_insights(user_id=user_id, body_state=body_state, health_metrics=health_metrics)

def finalize_if_queue_empty(redis_cli, user_id, *, session_id, local_timestamp, body_simulator_service, insights_service, chat_service):
    remaining = get_active_events(redis_cli, user_id)
    if not remaining:
        snapshot = get_snapshot(redis_cli, user_id)
        if snapshot:
            asyncio.create_task(_persist_snapshot(body_simulator_service, user_id, snapshot, session_id, local_timestamp))
            asyncio.create_task(_generate_insights_after_persist(insights_service, chat_service, user_id, snapshot))
        redis_cli.delete(f"user:{user_id}:body_state")

# ----------------------------------------------------------------------
def update_user_state(
    redis_cli: Redis,
    user_id: str,
    *,
    session_id: str,
    local_timestamp_str: str,
    body_simulator_service,
    insights_service,
    chat_service,
) -> None:
    """
    • 현재 진행 중인 모든 이벤트를 재생(simulate)해 Redis snapshot을 수정
    • 완료된 이벤트는 삭제
    • 이벤트가 전부 끝났으면 snapshot 을 DB 로 저장하고 Redis 캐시를 제거
    """
    now_ts: int = int(time.time())                                    # epoch seconds
    local_timestamp = local_timestamp_str or datetime.datetime.utcfromtimestamp(now_ts).isoformat()

    events = get_active_events(redis_cli, user_id)

    for event in events:
        duration = max(float(event.get("duration", 0.0)), 1.0)
        progress = clamp((now_ts - event["startTime"]) / duration)
        value = interpolate_value(event["from"], event["to"], progress)

        patch_snapshot(redis_cli, user_id, event["target"], event["metric"], value)

        if progress >= 1.0:
            finalize_if_queue_empty(
                redis_cli,
                user_id,
                session_id=session_id,
                local_timestamp=local_timestamp,
                body_simulator_service=body_simulator_service,
                insights_service=insights_service,
                chat_service=chat_service,
            )
            remove_event(redis_cli, user_id, event)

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