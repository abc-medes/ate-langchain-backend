from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime, timezone

class InsightItem(BaseModel):
    icon: str
    title: str
    value: str
    advice: str
    priority: int = Field(ge=1, le=5)
    category: str

class InsightsRecord(BaseModel):
    id: Optional[str] = None
    user_id: str
    insights: List[InsightItem]
    body_state_snapshot: Dict[str, Any]
    created_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(timezone.utc))