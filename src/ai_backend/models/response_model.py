from typing import Any, Dict, Optional, Union

from pydantic import BaseModel


class SettingsOrMemoryResponse(BaseModel):
    """Unified response model for settings or memory processing"""
    path: str  # "ai_settings", "long_term_memory", "ignored", "error"
    updated_value: Optional[Union[Dict[str, Any], None]] = None

class AISettingsResponse(BaseModel):
    """Response model for AI settings processing"""
    path: str = "ai_settings"
    updated_value: Dict[str, Any]

class LongTermMemoryResponse(BaseModel):
    """Response model for long-term memory processing"""
    path: str = "long_term_memory"
    updated_value: Dict[str, Any]

class IgnoredResponse(BaseModel):
    """Response model for ignored inputs"""
    path: str = "ignored"
    updated_value: None = None

class ErrorResponse(BaseModel):
    """Response model for errors"""
    path: str = "error"
    updated_value: None = None