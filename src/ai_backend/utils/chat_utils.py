from datetime import datetime, timedelta, timezone
from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from supabase import create_client
from ai_backend.config import SUPABASE_PRIVATE_KEY, SUPABASE_URL
from langchain_openai import  ChatOpenAI
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from ai_backend.prompts.vector_store import VectorStore

supabase_client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)
llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5)

embeddings = OpenAIEmbeddings()

class ChatUtils:
    pass