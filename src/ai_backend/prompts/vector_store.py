from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from ai_backend.prompts.memory_assistant import MEMORY_ASSISTANT_PROMPT
from langchain_openai import OpenAIEmbeddings
from supabase import create_client
from langchain_community.vectorstores import SupabaseVectorStore
from ai_backend.config import SUPABASE_URL, SUPABASE_PRIVATE_KEY


supabase_client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)

embeddings = OpenAIEmbeddings()

system_prompt_store = SupabaseVectorStore(
    client=supabase_client,
    embedding=embeddings,
    table_name="system_prompts",
    query_name="match_system_prompts"
)

class VectorStore:
    @staticmethod
    async def store_system_prompt(prompt_type: str) -> dict:
        """
        Store a system prompt's embedding in the vector database using SupabaseVectorStore.
        These prompts are global and available to all chat rooms.
        """
        try:
            # Get the appropriate prompt text based on type
            prompt_text = HEALTH_ASSISTANT_PROMPT if prompt_type == 'health_assistant' else MEMORY_ASSISTANT_PROMPT
            
            # Store using SupabaseVectorStore
            system_prompt_store.add_texts(
                texts=[prompt_text],
                metadatas=[{
                    "prompt_type": prompt_type,
                    "is_global": True
                }]
            )
                
            return {"status": "success", "prompt_type": prompt_type}
        except Exception as e:
            print(f"Error storing system prompt: {str(e)}")
            return None