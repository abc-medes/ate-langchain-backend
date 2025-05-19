import re
import json
from ai_backend.config import SUPABASE_URL, SUPABASE_PRIVATE_KEY

from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import SupabaseVectorStore
from supabase import create_client
from rapidfuzz import process
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone

supabase_client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)

embeddings = OpenAIEmbeddings()

vectorstore = SupabaseVectorStore(
    client=supabase_client,
    embedding=embeddings,
    table_name="food_items", 
    query_name="match_food",
)

llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5)

class ChatService:

    now = datetime.now(timezone.utc).isoformat()

    def extract_json(response_text):
        """Extract JSON content from Markdown-formatted response."""
        match = re.search(r"```json\n([\s\S]+?)\n```", response_text)
        return match.group(1) if match else response_text


    def extract_food_names(food_input: str):
        """
        Extracts multiple food names from user input using regex.
        Supports comma, space, and 'and' as separators.
        """
        food_names = re.split(r",|\band\b", food_input)
        return [food.strip() for food in food_names if food.strip()]


    async def normalize_food_name(food_name: str):
        """
        Finds the best-matching food name in Supabase using fuzzy matching.
        If a similar name exists (above 90% similarity), return it.
        """
        try:
            response = await supabase_client.table("food_items").select("name").execute()

            if not response.data:
                return food_name  # If no existing data, return as is

            existing_names = [food["name"] for food in response.data]

            match_result = process.extractOne(food_name, existing_names)

            if match_result:
                best_match, score = match_result[:2]  # Extract first two values safely

                if score >= 90:
                    print(f"🔄 Normalizing '{food_name}' → '{best_match}' (Score: {score})")
                    return best_match  # Return corrected name if confidence is high

        except Exception as e:
            print("🚨 Error in name normalization:", e)

        return food_name  # If no match, return original


    # ✅ Store food data in Supabase
    def store_food_in_supabase(food_name: str, nutrition_data: dict):
        """
        Stores a food name and its dynamic nutrition data in Supabase as JSONB.
        """
        try:
            normalized_name = normalize_food_name(food_name)

            embedding_vector = embeddings.embed_query(normalized_name)  # Convert to vector

            response = (
                supabase_client.table("food_items")
                .upsert(
                    {
                        "name": normalized_name,
                        "nutrition": json.dumps(nutrition_data),  # Store as JSONB
                        "embedding": embedding_vector,
                    }
                )
                .execute()
            )

            print("✅ Successfully stored food data:", response)
            return response
        except Exception as e:
            print("🚨 Error storing food in Supabase:", e)
            return None


    # ✅ Search for food in Supabase using vector similarity
    async def search_foods_in_supabase(food_names: list, k=3, similarity_threshold=0.90):
        """
        Searches multiple food items in Supabase using vector similarity.
        Returns a dictionary with food names as keys and their nutrition info.
        """
        results = {}

        for food_name in food_names:
            try:
                normalized_name = await normalize_food_name(food_name)
                query_embedding = embeddings.embed_query(
                    normalized_name
                )  # Convert to vector
                response = supabase_client.rpc(
                    "match_food", {"query_embedding": query_embedding, "match_count": k}
                ).execute()

                # Extract best matches
                filtered_results = [
                    food
                    for food in response.data
                    if food["similarity"] >= similarity_threshold
                ]
                sorted_results = sorted(
                    filtered_results, key=lambda x: x["similarity"], reverse=True
                )

                # Store result in dictionary
                results[normalized_name] = sorted_results[0] if sorted_results else None

            except Exception as e:
                print(f"🚨 Error searching '{normalized_name}' in Supabase:", e)
                results[normalized_name] = None

        return results



    async def get_chat_history(user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
            """Retrieve recent chat history for a user."""
            try:
                response = supabase_client.table('chat_history')\
                    .select('*')\
                    .eq('user_id', user_id)\
                    .order('created_at', desc=True)\
                    .limit(limit)\
                    .execute()
                
                return response.data
            except Exception as e:
                print(f"Error retrieving chat history: {str(e)}")
                return []

    @staticmethod
    async def store_message(user_id: str, message: str, is_user: bool = True) -> Dict[str, Any]:
        """Store a message in the chat history and vectorize user messages."""
        try:
            message_data = {
                'user_id': user_id,
                'message': message,
                'is_user': is_user,
                'created_at': datetime.utcnow().isoformat()
            }

            response = supabase_client.table('chat_history')\
                .insert(message_data)\
                .execute()
            stored_message = response.data[0]

            # ✅ If it's a user message, vectorize and store it
            if is_user:
                embedding_vector = embeddings.embed_query(message)

                # Find chat_room_id for the user
                chat_room_response = supabase_client.table("chat_rooms")\
                    .select("id")\
                    .eq("user_id", user_id)\
                    .maybe_single()\
                    .execute()

                chat_room_id = chat_room_response.data["id"] if chat_room_response.data else None

                if chat_room_id:
                    vector_data = {
                        "user_id": user_id,
                        "chat_room_id": chat_room_id,
                        "content": message,
                        "embedding": embedding_vector,
                        "type": "user_memory",
                        "source": "user",
                        "created_at": datetime.utcnow().isoformat()
                    }
                    supabase_client.table("vector_contexts").insert(vector_data).execute()

            return stored_message

        except Exception as e:
            print(f"Error storing message: {str(e)}")
            return {}

    @staticmethod
    async def format_chat_history(history: List[Dict[str, Any]]) -> str:
            """Format chat history for the LLM prompt."""
            formatted_history = []
            for msg in reversed(history):  # Reverse to get chronological order
                role = "User" if msg['is_user'] else "Assistant"
                formatted_history.append(f"{role}: {msg['message']}")
            
            return "\n".join(formatted_history)

    @staticmethod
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
    
    @staticmethod
    async def get_user_chat_summary(user_id: str) -> str:
        """
        Fetches the chat summary for a user from the chat_summary table.
        If no summary exists, generates one and stores it.
        """
        try:
            response = supabase_client.table('chat_summary')\
                .select('summary')\
                .eq('user_id', user_id)\
                .single()\
                .execute()
            if response.data:
                return response.data['summary']
        except Exception as e:
            print(f"Error fetching chat summary: {str(e)}")

        # If no summary exists, generate one
        summary = await ChatService.summarize_user_chat_history_by_time_buckets(user_id)
        try:
            supabase_client.table('chat_summary')\
                .upsert({
                    'user_id': user_id, 
                    'summary': summary, 
                    'updated_at': datetime.now(timezone.utc).isoformat()
                })\
                .execute()
        except Exception as e:
            print(f"Error storing chat summary: {str(e)}")
        return summary
    
    @staticmethod
    async def store_memorized_data(user_id: str, data: str) -> None:
        """
        Store memorized data in health_metrics table under user_input_data.memorized_data
        """
        try:
            # Clean the data by removing markdown code block markers
            cleaned_data = ChatService.extract_json(data)
            
            response = supabase_client.table('health_metrics')\
                .select('health_metrics')\
                .eq('user_id', user_id)\
                .execute()
            
            current_metrics = response.data[0]['health_metrics'] if response.data else {
                "user_input_data": {},
                "auto_detected_data": {},
                "environmental_data": {}
            }
            
            if 'user_input_data' not in current_metrics:
                current_metrics['user_input_data'] = {}
                
            if 'memorized_data' not in current_metrics['user_input_data']:
                current_metrics['user_input_data']['memorized_data'] = {}
                
            insights_data = json.loads(cleaned_data)
            
            for insight in insights_data.get('insights', []):
                insight_type = insight['type']
                if insight_type not in current_metrics['user_input_data']['memorized_data']:
                    current_metrics['user_input_data']['memorized_data'][insight_type] = []
                
                if insight['value'] not in current_metrics['user_input_data']['memorized_data'][insight_type]:
                    current_metrics['user_input_data']['memorized_data'][insight_type].append(insight['value'])
            
            supabase_client.table('health_metrics')\
                .update({
                    'health_metrics': current_metrics,
                    'updated_at': ChatService.now
                })\
                .eq('user_id', user_id)\
                .execute()
                
        except Exception as e:
            print(f"Error storing memorized data: {str(e)}")
            print(f"User ID: {user_id}")
            print(f"Original data: {data}")
            print(f"Cleaned data: {cleaned_data}")
            print(f"Current metrics: {current_metrics}")

    @staticmethod
    async def get_memorized_data(user_id: str) -> dict:
        """
        Fetches memorized data for a user from the health_metrics table.
        """
        try:
            response = supabase_client.table('health_metrics')\
                .select('health_metrics')\
                .eq('user_id', user_id)\
                .execute()
            return response.data[0]['health_metrics']
        except Exception as e:
            print(f"Error fetching memorized data: {str(e)}")

    
    @staticmethod
    async def create_chat_room_for_user(user_id: str) -> dict:
        """
        Creates a chat room for a user after onboarding completion.
        If a room already exists, it returns the existing one.
        """
        try:
            
            # First check if room exists
            response = supabase_client.table("chat_rooms")\
                .select("*")\
                .eq("user_id", user_id)\
                .maybe_single()\
                .execute()
            

            if response and response.data:
                print(f"Found existing room: {response.data}")
                return response.data

            # If no room exists, create new one
            new_room = {
                "user_id": user_id,
                "created_at": datetime.utcnow().isoformat()
            }
            

            insert_response = supabase_client.table("chat_rooms")\
                .insert(new_room)\
                .execute()
            

            if not insert_response or not insert_response.data:
                return None

            created_room = insert_response.data[0]
        
            embedding_vector = embeddings.embed_query(HEALTH_ASSISTANT_PROMPT)

            vector_data = {
                "user_id": user_id,
                "chat_room_id": created_room["id"],
                "content": HEALTH_ASSISTANT_PROMPT,
                "embedding": embedding_vector,
                "type": "system_prompt",
                "source": "system",
                "created_at": datetime.utcnow().isoformat()
            }

            supabase_client.table("vector_contexts")\
                .insert(vector_data)\
                .execute()

            return created_room
        except Exception as e:
            print(f"Error creating chat room for user {user_id}: {str(e)}")
            return None