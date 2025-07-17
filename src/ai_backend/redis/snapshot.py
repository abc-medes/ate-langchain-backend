from redis import Redis
import json
from typing import Dict, Any, Optional

def set_snapshot(redis_cli: Redis, user_id: str, body_state: Dict[str, Any]) -> None:
    redis_cli.set(f"user:{user_id}:state", json.dumps(body_state))

def get_snapshot(redis_cli: Redis, user_id: str) -> Optional[Dict[str, Any]]:
    val = redis_cli.get(f"user:{user_id}:state")
    return json.loads(val) if val else None

def patch_snapshot(redis_cli: Redis, user_id: str, organ: str, metric: str, new_val: float):
    state = get_snapshot(redis_cli, user_id) or {}
    state.setdefault(organ, {})[metric] = new_val
    set_snapshot(redis_cli, user_id, state)