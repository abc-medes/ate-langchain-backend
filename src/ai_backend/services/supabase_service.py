import re
import json
from ai_backend.config import SUPABASE_URL, SUPABASE_PRIVATE_KEY

from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import SupabaseVectorStore
from supabase import create_client
from rapidfuzz import process
from typing import List, Dict, Any, Optional
from datetime import datetime

supabase_client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)

embeddings = OpenAIEmbeddings()

vectorstore = SupabaseVectorStore(
    client=supabase_client,
    embedding=embeddings,
    table_name="food_items", 
    query_name="match_food",
)

llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5)

class SupabaseService:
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
            """Store a message in the chat history."""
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
                
                return response.data[0]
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