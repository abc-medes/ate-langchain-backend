from pydantic import BaseModel, Field
from typing import Optional, Literal
from uuid import UUID
from datetime import datetime

class VectorContext(BaseModel):
    id: Optional[UUID] = None
    user_id: UUID
    chat_room_id: UUID
    content: str
    embedding: list[float]
    type: Literal['system_prompt', 'chat_summary', 'user_memory', 'insight', 'guideline']
    topic: Optional[str] = None
    source: Optional[str] = None  # 'user', 'assistant', 'memory_worker'
    time_bucket: Optional[str] = None
    created_at: Optional[datetime] = None
    importance: Optional[str] = None
    confidence: Optional[float] = None