from langchain_openai import ChatOpenAI
from ai_backend.config import OPENAI_API_KEY
from langsmith import trace

# Initialize OpenAI LLM
llm = ChatOpenAI(model_name="gpt-4o", temperature=0.7, api_key=OPENAI_API_KEY)

# Store chat histories by user_id

def generate_contextual_health_response():
    """Generate a contextual health response using OpenAI LLM with user-specific chat history."""
    with trace(name="generate_contextual_health_response"):
        return "response"