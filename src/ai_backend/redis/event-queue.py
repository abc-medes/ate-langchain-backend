from redis import Redis
import json, time
from typing import Dict, Any

def add_event(redis_cli: Redis, user_id: str, event: Dict[str, Any]) -> None:
    key   = f"user:{user_id}:event_queue"
    score = float(event.get("startTime", time.time()))
    redis_cli.zadd(key, {json.dumps(event): score})