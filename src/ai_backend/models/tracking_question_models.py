# /Users/home/Developer/ate-langchain-backend/src/ai_backend/models/tracking_question_models.py
from pydantic import BaseModel, Field
from typing import Optional, List, Literal, Dict, Any

class DataCapture(BaseModel):
    type: Literal["trend"]
    metric: str
    value_type: Literal["band", "range"]
    value_label: str
    unit: str
    normalized_value: Optional[float] = None

class QuestionOption(BaseModel):
    id: str
    label: str
    selection_key: str
    effect_tags: Optional[List[str]] = None
    instant_feedback: str
    data_capture: Optional[DataCapture] = None

class TrackingQuestion(BaseModel):
    id: str
    category: Literal["TRACKING"] = "TRACKING"
    system: Literal["Brain","Heart","Lungs","Liver","Stomach","Intestines","Kidneys","Endocrine","Nervous"]
    metric: str                           # e.g., "weight_kg"
    question_tag: str = "general"
    priority: float = 0.0
    question: str
    rationale: Optional[str] = None
    options: List[QuestionOption]

class TrackingQuestionBatch(BaseModel):
    questions: List[TrackingQuestion]
    language: str

class UserQuestionBinding(BaseModel):
    user_id: str
    session_id: Optional[str] = None
    question_id: str
    question_tag: str
    system: Optional[Literal["Brain","Heart","Lungs","Liver","Stomach","Intestines","Kidneys","Endocrine","Nervous"]] = None
    metric: Optional[str] = None
    priority: Optional[float] = 0.0

    option_id: Optional[str] = None
    selection_key: Optional[str] = None

    data_capture: Optional[Dict[str, Any]] = None
    client_local_timestamp_iso: Optional[str] = None

    status: Literal["pending","selected","dismissed"] = "pending"
    generated_for_body_state_at: Optional[str] = None
    answered_at: Optional[str] = None

# class UserSelectionRequest(BaseModel):
#     question_id: str
#     question_tag: str
#     option_id: str
#     selection_key: str
#     session_id: Optional[str] = None
#     client_local_timestamp_iso: Optional[str] = None