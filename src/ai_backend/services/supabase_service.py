import re
import json
from ai_backend.config import SUPABASE_URL, SUPABASE_PRIVATE_KEY

from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import SupabaseVectorStore
from supabase import create_client

# Initialize Supabase client
supabase_client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)

# Initialize embeddings and vector store
embeddings = OpenAIEmbeddings()

vectorstore = SupabaseVectorStore(
    client=supabase_client,
    embedding=embeddings,
    table_name="food_data",  # Ensure this matches your table in Supabase
    query_name="match_food",
)

llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5)


def extract_json(response_text):
    """Extract JSON content from Markdown-formatted response."""
    match = re.search(r"```json\n([\s\S]+?)\n```", response_text)
    return match.group(1) if match else response_text


# ✅ Store food data in Supabase
def store_food_in_supabase(food_name: str, calories: float, protein: float, carbs: float, fat: float):
    """
    Stores a food name and its nutrition data as a vector embedding in Supabase.
    """
    try:
        embedding_vector = embeddings.embed_query(food_name)  # Convert to vector

        response = supabase_client.table("food_data").insert({
            "name": food_name,
            "calories": calories,
            "protein": protein,
            "carbs": carbs,
            "fat": fat,
            "embedding": embedding_vector
        }).execute()

        print("✅ Successfully stored food data:", response)
        return response
    except Exception as e:
        print("🚨 Error storing food in Supabase:", e)
        return None


# ✅ Search for food in Supabase using vector similarity
def search_food_in_supabase(food_name: str, k=3):
    """
    Searches for the most similar food items in the database using vector search.
    """
    try:
        query_embedding = embeddings.embed_query(food_name)  # Convert to vector

        response = supabase_client.rpc(
            "match_food",
            {"query_embedding": query_embedding, "match_count": k}
        ).execute()

        if response and "data" in response:
            return response["data"]
        else:
            print("⚠️ No similar foods found.")
            return []
    except Exception as e:
        print("🚨 Error searching food in Supabase:", e)
        return []


# ✅ Retrieve food-related information and generate a response
def generate_rag_food_response(food_name: str):
    """
    Uses a RAG approach to retrieve food information and generate a structured response.
    """
    retrieved_foods = search_food_in_supabase(food_name)
    
    if not retrieved_foods:
        return {"message": "Food not found. Consider adding it to the database."}

    context = "\n".join([f"{food['name']}: {food['calories']} kcal, {food['protein']}g protein, {food['carbs']}g carbs, {food['fat']}g fat"
                          for food in retrieved_foods])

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

    print(f"🔍 Raw LLM Response: {response.content}")

    if not response.content.strip():
        raise ValueError("OpenAI returned an empty response.")

    cleaned_response = extract_json(response.content)

    try:
        return json.loads(cleaned_response)
    except json.JSONDecodeError as e:
        raise ValueError(f"Failed to parse JSON response: {response.content}") from e