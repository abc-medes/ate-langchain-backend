import re
import json
from ai_backend.config import SUPABASE_URL, SUPABASE_PRIVATE_KEY

from ai_backend.prompts.body_simulator import BODY_SIMULATOR_PROMPT_STR
from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from ai_backend.utils.chat_utils import ChatUtils
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import SupabaseVectorStore
from supabase import create_client
from rapidfuzz import process
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone

from langgraph.graph import StateGraph, END
from typing import TypedDict, Annotated, Sequence
import operator
from langchain_core.runnables import RunnableConfig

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

    # def extract_json(response_text):
    #     """Extract JSON content from Markdown-formatted response."""
    #     match = re.search(r"```json\n([\s\S]+?)\n```", response_text)
    #     return match.group(1) if match else response_text


    # def extract_food_names(food_input: str):
    #     """
    #     Extracts multiple food names from user input using regex.
    #     Supports comma, space, and 'and' as separators.
    #     """
    #     food_names = re.split(r",|\band\b", food_input)
    #     return [food.strip() for food in food_names if food.strip()]


    # async def normalize_food_name(food_name: str):
    #     """
    #     Finds the best-matching food name in Supabase using fuzzy matching.
    #     If a similar name exists (above 90% similarity), return it.
    #     """
    #     try:
    #         response = await supabase_client.table("food_items").select("name").execute()

    #         if not response.data:
    #             return food_name  # If no existing data, return as is

    #         existing_names = [food["name"] for food in response.data]

    #         match_result = process.extractOne(food_name, existing_names)

    #         if match_result:
    #             best_match, score = match_result[:2]  # Extract first two values safely

    #             if score >= 90:
    #                 print(f"🔄 Normalizing '{food_name}' → '{best_match}' (Score: {score})")
    #                 return best_match  # Return corrected name if confidence is high

    #     except Exception as e:
    #         print("🚨 Error in name normalization:", e)

    #     return food_name  # If no match, return original


    # # ✅ Store food data in Supabase
    # def store_food_in_supabase(food_name: str, nutrition_data: dict):
    #     """
    #     Stores a food name and its dynamic nutrition data in Supabase as JSONB.
    #     """
    #     try:
    #         normalized_name = normalize_food_name(food_name)

    #         embedding_vector = embeddings.embed_query(normalized_name)  # Convert to vector

    #         response = (
    #             supabase_client.table("food_items")
    #             .upsert(
    #                 {
    #                     "name": normalized_name,
    #                     "nutrition": json.dumps(nutrition_data),  # Store as JSONB
    #                     "embedding": embedding_vector,
    #                 }
    #             )
    #             .execute()
    #         )

    #         print("✅ Successfully stored food data:", response)
    #         return response
    #     except Exception as e:
    #         print("🚨 Error storing food in Supabase:", e)
    #         return None


    # # ✅ Search for food in Supabase using vector similarity
    # async def search_foods_in_supabase(food_names: list, k=3, similarity_threshold=0.90):
    #     """
    #     Searches multiple food items in Supabase using vector similarity.
    #     Returns a dictionary with food names as keys and their nutrition info.
    #     """
    #     results = {}

    #     for food_name in food_names:
    #         try:
    #             normalized_name = await normalize_food_name(food_name)
    #             query_embedding = embeddings.embed_query(
    #                 normalized_name
    #             )  # Convert to vector
    #             response = supabase_client.rpc(
    #                 "match_food", {"query_embedding": query_embedding, "match_count": k}
    #             ).execute()

    #             # Extract best matches
    #             filtered_results = [
    #                 food
    #                 for food in response.data
    #                 if food["similarity"] >= similarity_threshold
    #             ]
    #             sorted_results = sorted(
    #                 filtered_results, key=lambda x: x["similarity"], reverse=True
    #             )

    #             # Store result in dictionary
    #             results[normalized_name] = sorted_results[0] if sorted_results else None

    #         except Exception as e:
    #             print(f"🚨 Error searching '{normalized_name}' in Supabase:", e)
    #             results[normalized_name] = None

    #     return results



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
                        "importance": "medium",
                        "confidence": 1.0,
                        "created_at": datetime.utcnow().isoformat()
                    }
                    supabase_client.table("vector_contexts").insert(vector_data).execute()

                summary_vector_data = {
                        "user_id": user_id,
                        "chat_room_id": chat_room_id,
                        "content": message,
                        "embedding": embedding_vector,
                        "type": "chat_summary",  # distinguish from user_memory/system_prompt
                        "source": "user",
                        "importance": "high",  # prioritize for summarization
                        "confidence": 1.0,
                        "created_at": datetime.utcnow().isoformat()
                    }
                supabase_client.table("vector_contexts").insert(summary_vector_data).execute()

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
        summary = await ChatUtils.summarize_user_chat_history_by_time_buckets(user_id)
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
            cleaned_data = ChatService.extract_json(data)
            
            response = supabase_client.table('health_metrics')\
                .select('health_metrics')\
                .eq('user_id', user_id)\
                .execute()
            
            current_metrics = response.data[0]['health_metrics'] if response.data and response.data[0].get('health_metrics') else {
                "user_input_data": {},
                "auto_detected_data": {},
                "environmental_data": {},
                "body_simulator_data": { # Ensure body_simulator_data key exists on initialization
                    "state": {},
                    "last_updated_at": None # Or a very old placeholder date string
                }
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
                .maybe_single()\
                .execute()
            
            # If response.data is None or 'health_metrics' is not in response.data, return empty dict
            if not response.data or 'health_metrics' not in response.data:
                return {} 
            return response.data['health_metrics']
        except Exception as e:
            print(f"Error fetching memorized data for user {user_id}: {str(e)}")
            return {} # Return empty dict on error

    @staticmethod
    async def get_body_simulator_state(user_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves the body simulator state and its last update timestamp for a user
        from the 'health_metrics' table.
        Returns a dict like {'state': <dict>, 'last_updated_at': <datetime_object>} or None.
        """
        try:
            response = supabase_client.table('health_metrics')\
                .select('health_metrics')\
                .eq('user_id', user_id)\
                .maybe_single()\
                .execute()

            if response.data and 'health_metrics' in response.data and response.data['health_metrics']:
                health_metrics = response.data['health_metrics']
                if 'body_simulator_data' in health_metrics and \
                   'state' in health_metrics['body_simulator_data'] and \
                   'last_updated_at' in health_metrics['body_simulator_data']:
                    
                    # Parse the ISO string timestamp back into a datetime object
                    last_updated_at_str = health_metrics['body_simulator_data']['last_updated_at']
                    # Ensure last_updated_at is timezone-aware (UTC)
                    last_updated_at_dt = datetime.fromisoformat(last_updated_at_str.replace('Z', '+00:00'))
                    if last_updated_at_dt.tzinfo is None:
                        last_updated_at_dt = last_updated_at_dt.replace(tzinfo=timezone.utc)
                        
                    return {
                        'state': health_metrics['body_simulator_data']['state'],
                        'last_updated_at': last_updated_at_dt
                    }
            return None  # No data, no health_metrics, or no body_simulator_data
        except Exception as e:
            print(f"Error retrieving body simulator state for user {user_id}: {str(e)}")
            return None

    @staticmethod
    async def store_body_simulator_state(user_id: str, state: Dict[str, Any], timestamp: datetime) -> None:
        """
        Stores the body simulator state and its update timestamp into the 'health_metrics' table
        under a 'body_simulator_data' key.
        """
        try:
            # Ensure timestamp is timezone-aware and in UTC for consistent storage
            if timestamp.tzinfo is None:
                aware_timestamp = timestamp.replace(tzinfo=timezone.utc)
            else:
                aware_timestamp = timestamp.astimezone(timezone.utc)
            
            timestamp_str = aware_timestamp.isoformat()

            # Fetch existing health_metrics or initialize if not present
            response = supabase_client.table('health_metrics')\
                .select('health_metrics')\
                .eq('user_id', user_id)\
                .maybe_single()\
                .execute()

            current_health_metrics = {}
            if response.data and 'health_metrics' in response.data and response.data['health_metrics']:
                current_health_metrics = response.data['health_metrics']
            
            # Ensure the main keys exist
            if 'user_input_data' not in current_health_metrics:
                current_health_metrics['user_input_data'] = {}
            if 'auto_detected_data' not in current_health_metrics:
                current_health_metrics['auto_detected_data'] = {}
            if 'environmental_data' not in current_health_metrics:
                current_health_metrics['environmental_data'] = {}

            # Add or update body_simulator_data
            current_health_metrics['body_simulator_data'] = {
                'state': state,
                'last_updated_at': timestamp_str # Store as ISO string
            }
            
            # Upsert the entire health_metrics object
            # Note: Supabase upsert requires a primary key or unique constraint to be defined
            # Assuming 'user_id' is the primary key for 'health_metrics' table
            upsert_response = supabase_client.table('health_metrics')\
                .upsert({
                    'user_id': user_id, 
                    'health_metrics': current_health_metrics,
                    'updated_at': datetime.now(timezone.utc).isoformat() # Update the main row's updated_at
                })\
                .execute()
            
            if upsert_response.data:
                print(f"Successfully stored body simulator state for user {user_id}")
            else:
                print(f"Warning/Error: Storing body simulator state for user {user_id} did not return data. Response: {upsert_response}")


        except Exception as e:
            print(f"Error storing body simulator state for user {user_id}: {str(e)}")
    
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

            existing_health_assistant_prompt = supabase_client.table("vector_contexts")\
                .select("content", "embedding")\
                .eq("type", "system_prompt")\
                .eq("source", "system_shared")\
                .maybe_single()\
                .execute()
            
            existing_body_simulator_prompt = supabase_client.table("vector_contexts")\
                .select("content", "embedding")\
                .eq("type", "system_prompt")\
                .eq("source", "system_shared")\
                .maybe_single()\
                .execute()
            
            embedding_health_assistant_vector = None
            embedding_body_simulator_vector = None
            
            if existing_health_assistant_prompt and existing_health_assistant_prompt.data:
                embedding_health_assistant_vector = existing_health_assistant_prompt.data["embedding"]
            else:
                embedding_health_assistant_vector = embeddings.embed_query(HEALTH_ASSISTANT_PROMPT)

            if existing_body_simulator_prompt and existing_body_simulator_prompt.data:
                embedding_body_simulator_vector = existing_body_simulator_prompt.data["embedding"]
            else:
                embedding_body_simulator_vector = embeddings.embed_query(BODY_SIMULATOR_PROMPT_STR)
               
            vector_health_assistant_data = {
                "user_id": user_id,
                "chat_room_id": created_room["id"],
                "content": HEALTH_ASSISTANT_PROMPT,
                "embedding": embedding_health_assistant_vector,
                "type": "system_prompt",
                "source": "system",
                "importance": "high",
                "confidence": 1.0,
                "created_at": datetime.utcnow().isoformat()
            }

            vector_data_body_simulator = {
                "user_id": user_id,
                "chat_room_id": created_room["id"],
                "content": BODY_SIMULATOR_PROMPT_STR,
                "embedding": embedding_body_simulator_vector,
                "type": "system_prompt",
                "source": "system",
                "importance": "high",
                "confidence": 1.0,
                "created_at": datetime.utcnow().isoformat()
            }

            supabase_client.table("vector_contexts")\
                .insert(vector_health_assistant_data)\
                .execute()
            
            supabase_client.table("vector_contexts")\
                .insert(vector_data_body_simulator)\
                .execute()

            return created_room
        except Exception as e:
            print(f"Error creating chat room for user {user_id}: {str(e)}")
            return None
    
    @staticmethod
    def get_retrieval_context(user_id: str, query: str, k: int = 5) -> List[Document]:
        """
        Uses vector similarity to fetch top context chunks for a user.
        """
        query_vector = embeddings.embed_query(query)

        response = supabase_client.rpc("match_vectors_filtered", {
            "query_embedding": query_vector,
            "match_count": k,
            "filter_user_id": user_id
        }).execute()

        if not response or not response.data:
            return []

        return [
            Document(
                page_content=item["content"],
                metadata={
                    "type": item.get("type"),
                    "topic": item.get("topic"),
                    "importance": item.get("importance"),
                    "similarity": item.get("similarity"),
                }
            )
            for item in response.data
        ]