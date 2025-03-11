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


def normalize_food_name(food_name: str):
    """
    Finds the best-matching food name in Supabase using fuzzy matching.
    If a similar name exists, return the correct name.
    """
    try:
        response = supabase_client.table("food_items").select("name").execute()

        if not response.data:
            return food_name
        existing_names = [food["name"] for food in response.data]

        best_match, score = process.extractOne(food_name, existing_names)

        if score >= 90:
            print(f"🔄 Normalizing '{food_name}' → '{best_match}' (Score: {score})")
            return best_match

    except Exception as e:
        print("🚨 Error in name normalization:", e)

    return food_name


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
def search_food_in_supabase(food_name: str, k=3, similarity_threshold=0.90):
    """
    Searches for the most similar food items in the database using vector search.
    """
    try:
        query_embedding = embeddings.embed_query(food_name)  # Convert to vector
        print(f"🔍 Query Embedding: {query_embedding}")  # Debugging line

        response = supabase_client.rpc(
            "match_food", {"query_embedding": query_embedding, "match_count": k}
        ).execute()

        print(f"🔍 Supabase Response: {response}")

        filtered_results = [
            food for food in response.data if food["similarity"] >= similarity_threshold
        ]

        sorted_results = sorted(
            filtered_results, key=lambda x: x["similarity"], reverse=True
        )

        return response.data
    except Exception as e:
        print("🚨 Error searching food in Supabase:", e)
        return []


def generate_rag_food_response(food_name: str):
    """
    Retrieves food data from Supabase.
    If the food does not exist, generate a response using AI, then store it in Supabase.
    """
    retrieved_foods = search_food_in_supabase(food_name)

    # If food is found, return structured response
    if retrieved_foods:
        context = "\n".join(
            [
                f"{food['name']}: {json.loads(food['nutrition'])['calories']} kcal, "
                f"{json.loads(food['nutrition'])['protein']}g protein, "
                f"{json.loads(food['nutrition'])['carbs']}g carbs, "
                f"{json.loads(food['nutrition'])['fat']}g fat"
                for food in retrieved_foods
            ]
        )

        prompt = f"""
        Use the provided context to answer the user's query in a structured JSON format.

        Context:
        {context}

        User Query: What are the nutritional values of {food_name}?

        Return the response as JSON:
        {{
            "query": "{food_name}",
            "answer": "<your generated answer>",
            "sources": [
                {{"title": "Food Data Source", "url": "https://example.com"}}
            ]
        }}
        """
        response = llm.invoke(prompt)
        return json.loads(extract_json(response.content))

    # If food is not found, generate response and store it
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

    # Parse AI-generated JSON response
    try:
        parsed_data = json.loads(extract_json(ai_response.content))
    except json.JSONDecodeError as e:
        raise ValueError(f"Failed to parse AI response: {ai_response.content}") from e

    # Store the AI-generated data in Supabase
    store_food_in_supabase(
        food_name=parsed_data["name"],
        nutrition_data={
            "calories": parsed_data["calories"],
            "protein": parsed_data["protein"],
            "carbs": parsed_data["carbs"],
            "fat": parsed_data["fat"],
        },
    )

    return parsed_data
