from fastapi import APIRouter
from pydantic import BaseModel
from ai_backend.services.supabase_service import (
    store_food_in_supabase,
    search_foods_in_supabase,
)

router = APIRouter()


class DocumentRequest(BaseModel):
    text: str


class QueryRequest(BaseModel):
    query: str


@router.post("/store/")
def store_food_document_api(request: DocumentRequest):
    """Store document embeddings in Supabase."""
    return store_food_in_supabase(request.text)


@router.post("/query/")
def query_food_document_api(request: QueryRequest):
    """Retrieve relevant documents from Supabase."""
    return search_foods_in_supabase(request.query)
