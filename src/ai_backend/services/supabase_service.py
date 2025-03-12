import re
import json
from ai_backend.config import SUPABASE_URL, SUPABASE_PRIVATE_KEY

from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import SupabaseVectorStore
from supabase import create_client
from rapidfuzz import process

# Initialize Supabase client
supabase_client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)

# Initialize embeddings and vector store
embeddings = OpenAIEmbeddings()

vectorstore = SupabaseVectorStore(
    client=supabase_client,
    embedding=embeddings,
    table_name="food_items",  # Ensure this matches your table in Supabase
    query_name="match_food",
)

llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5)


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


def normalize_food_name(food_name: str):
    """
    Finds the best-matching food name in Supabase using fuzzy matching.
    If a similar name exists (above 90% similarity), return it.
    """
    try:
        response = supabase_client.table("food_items").select("name").execute()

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
def search_foods_in_supabase(food_names: list, k=3, similarity_threshold=0.90):
    """
    Searches multiple food items in Supabase using vector similarity.
    Returns a dictionary with food names as keys and their nutrition info.
    """
    results = {}

    for food_name in food_names:
        try:
            normalized_name = normalize_food_name(food_name)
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


def generate_rag_food_response(food_input: str):
    """
    Handles multiple food inputs.
    Searches for food data in Supabase.
    If not found, generates a response using AI, then stores it.
    """
    food_names = extract_food_names(food_input)  # Extract food names
    retrieved_foods = search_foods_in_supabase(food_names)

    final_results = {}

    for food_name, food_data in retrieved_foods.items():
        if food_data:
            # If found in Supabase, return structured response
            final_results[food_name] = {
                "name": food_data["name"],
                "calories": json.loads(food_data["nutrition"])["calories"],
                "protein": json.loads(food_data["nutrition"])["protein"],
                "carbs": json.loads(food_data["nutrition"])["carbs"],
                "fat": json.loads(food_data["nutrition"])["fat"],
            }
        else:
            # If not found, generate AI-based response and store it
            print(f"⚠️ {food_name} not found. Generating AI-based nutritional info.")

            ai_prompt = f"""
            Provide a structured nutritional breakdown for the food item '{food_name}'.
            Include calories, protein, carbohydrates, and fat.
            Return the response in JSON format:
            {{
                "name": "{food_name}",
                "calories": <calories>,
                "protein": <protein>,
                "carbs": <carbs>,
                "fat": <fat>
            }}
            """
            ai_response = llm.invoke(ai_prompt)

            try:
                parsed_data = json.loads(extract_json(ai_response.content))

                # Store AI-generated data in Supabase
                store_food_in_supabase(
                    food_name=parsed_data["name"],
                    nutrition_data={
                        "calories": parsed_data["calories"],
                        "protein": parsed_data["protein"],
                        "carbs": parsed_data["carbs"],
                        "fat": parsed_data["fat"],
                    },
                )

                final_results[food_name] = parsed_data  # Add new data to results

            except json.JSONDecodeError as e:
                print(
                    f"🚨 Failed to parse AI response for {food_name}: {ai_response.content}"
                )
                final_results[food_name] = None

    return final_results
