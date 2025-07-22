from pydantic import BaseModel, Field
from typing import Optional

class ChatMessageDTO(BaseModel):
    message: str
    is_user: bool
    user_id: Optional[str] = None
    hour: Optional[int] = None
    local_timestamp_str: str