from redis import Redis
import json
from typing import Dict, Any, Optional

from ai_backend.utils.health_score import calculate_overall_health_score

def set_snapshot(redis_cli: Redis, user_id: str, body_state: Dict[str, Any]) -> None:
    """Store the latest body_state and its computed health_score in Redis."""
    print("setting snapshot", body_state)
    redis_cli.set(f"user:{user_id}:body_state", json.dumps(body_state))

def get_snapshot(redis_cli: Redis, user_id: str) -> Optional[Dict[str, Any]]:
    val = redis_cli.get(f"user:{user_id}:body_state")
    return json.loads(val) if val else None

def patch_snapshot(redis_cli: Redis, user_id: str, organ: str, metric: str, new_val: float):
    """Update ONE metric inside the stored snapshot.

    - keeps the original snapshot shape (body_state, timestamps, id …)
    - recalculates the health_score after patching
    """
    snapshot = get_snapshot(redis_cli, user_id) or {}

    body_state = snapshot.get("body_state", {})
    body_state.setdefault(organ, {})[metric] = new_val
    snapshot["body_state"] = body_state

    # 2️⃣  health_score 재계산
    snapshot["health_score"] = calculate_overall_health_score(body_state)

    # 3️⃣  다시 저장
    set_snapshot(redis_cli, user_id, snapshot)