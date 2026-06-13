import logging

from langchain_community.vectorstores import SupabaseVectorStore
from langchain_openai import OpenAIEmbeddings
from supabase import create_client

from ai_backend.config import SUPABASE_PRIVATE_KEY, SUPABASE_URL
from ai_backend.prompts.body_simulator import BODY_SIMULATOR_PROMPT_STR
from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from ai_backend.prompts.memory_assistant import MEMORY_ASSISTANT_PROMPT

logger = logging.getLogger(__name__)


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
    async def store_system_prompt(PROMPT: str, prompt_type: str) -> dict:
        """
        Store a system prompt's embedding in the vector database using SupabaseVectorStore.
        These prompts are global and available to all chat rooms.
        """
        try:
            system_prompt_store.add_texts(
                texts=[PROMPT],
                metadatas=[{
                    "prompt_type": prompt_type,
                    "is_global": True
                }]
            )
                
            return {"status": "success", "prompt_type": prompt_type}
        except Exception as e:
            logger.error(f"Error storing system prompt: {str(e)}")
            return None
        
    async def store_all_system_prompts():
        await VectorStore.store_system_prompt(HEALTH_ASSISTANT_PROMPT, 'health_assistant')
        await VectorStore.store_system_prompt(MEMORY_ASSISTANT_PROMPT,'memory_assistant')
        await VectorStore.store_system_prompt(BODY_SIMULATOR_PROMPT_STR,'body_simulator')
    
    async def quik_fix_store_rag_context(prompt_text: str, prompt_type: str, topic: str = None):
        system_prompt_store.add_texts(
            texts=[prompt_text],
            metadatas=[{
                "prompt_type": prompt_type,
                "topic": topic,
                "is_global": True
            }]
        )

# docker-compose run --rm ai-backend python src/ai_backend/prompts/vector_store.py
if __name__ == "__main__":
    import asyncio
    logger.info("Storing all system prompts to vector store...")
    asyncio.run(VectorStore.store_all_system_prompts())
    logger.info("Done.")