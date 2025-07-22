from pydantic import BaseModel, Field
from typing import Optional

class ChatMessage(BaseModel):
    session_id: str
    message: str
    is_user: bool
    chat_offset: Optional[int] = None
    local_timestamp_str: str

class ChatMessageDTO(BaseModel):
    id: Optional[int] = None 
    user_id: str
    session_id: str
    message: str
    is_user: bool
    created_at: str 
    client_local_timestamp_iso: Optional[str] = None
    chat_offset: Optional[int] = None