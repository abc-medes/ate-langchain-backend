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
    async def summarize_user_chat_history_by_time_buckets(user_id: str) -> dict:
        """
        Summarizes a user's chat history by time buckets:
        - Last 1 day (most detailed)
        - 1 day to 1 week
        - 1 week to 1 month
        - 1 month to 1 year (most compressed)
        Returns a JSON object with summaries for each bucket.
        """
        
        now = datetime.now(timezone.utc)
        # Fetch all messages from the last year
        try:
            response = supabase_client.table('chat_history')\
                .select('*')\
                .eq('user_id', user_id)\
                .gte('created_at', (now - timedelta(days=365)).isoformat())\
                .order('created_at', desc=False)\
                .execute()
            history = response.data if response.data else []
        except Exception as e:
            print(f"Error fetching full chat history: {str(e)}")
            return {}

        # Group messages by time bucket
        buckets = {
            'last_1_day': [],
            'last_1_week': [],
            'last_1_month': [],
            'last_1_year': []
        }
        for msg in history:
            created_at = msg.get('created_at')
            if not created_at:
                continue
            # Parse created_at
            try:
                msg_time = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
            except Exception:
                continue
            delta = now - msg_time
            if delta <= timedelta(days=1):
                buckets['last_1_day'].append(msg)
            elif delta <= timedelta(weeks=1):
                buckets['last_1_week'].append(msg)
            elif delta <= timedelta(days=30):
                buckets['last_1_month'].append(msg)
            elif delta <= timedelta(days=365):
                buckets['last_1_year'].append(msg)

        # Helper to format messages for LLM
        def format_msgs(msgs):
            return '\n'.join([
                f"{'User' if m['is_user'] else 'Assistant'}: {m['message']}" for m in msgs
            ])

        # Summarize each bucket
        summaries = {}
        for bucket, msgs in buckets.items():
            if not msgs:
                summaries[bucket] = "No messages."
                continue
            # For last_1_day, return full text (up to 20 messages)
            if bucket == 'last_1_day':
                summaries[bucket] = format_msgs(msgs[-20:])
            else:
                # For other buckets, summarize if more than 3 messages
                if len(msgs) <= 3:
                    summaries[bucket] = format_msgs(msgs)
                else:
                    prompt = (
                        f"Summarize the following chat history between a user and an assistant. "
                        f"Focus on the main topics, important events, and user goals.\n\n" +
                        format_msgs(msgs)
                    )
                    try:
                        summary_resp = llm.invoke(prompt)
                        summaries[bucket] = summary_resp.content if hasattr(summary_resp, 'content') else str(summary_resp)
                    except Exception as e:
                        summaries[bucket] = f"[Summary failed: {str(e)}]"
        return summaries
    
    async def get_system_prompt(user_id: str) -> str:
        response = supabase_client.table("vector_contexts")\
            .select("content", "embedding")\
            .eq("type", "system_prompt")\
            .eq("source", "system_shared")\
            .maybe_single()\
            .execute()
        
        if response.data:
            return response.data["content"]
        else:
            return None
        
    async def get_system_prompt_embedding(user_id: str) -> str:
        response = supabase_client.table("vector_contexts")\
            .select("embedding")\
            .eq("type", "system_prompt")\
            .eq("source", "system_shared")\
            .execute()
        
        if response and response.data:
            return response.data["embedding"]
        else:
            return None
    