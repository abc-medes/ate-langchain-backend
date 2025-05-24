from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from ai_backend.prompts.memory_assistant import MEMORY_ASSISTANT_PROMPT
from ai_backend.services.chat_service import ChatService
from ai_backend.utils.chat_utils import ChatUtils
from langchain_openai import ChatOpenAI
from ai_backend.config import OPENAI_API_KEY
from langsmith import trace
from typing import  Optional

# Initialize OpenAI LLM
llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5, api_key=OPENAI_API_KEY)

# Store chat histories by user_id

class LLMService:
    async def generate_contextual_health_response(
        prompt: str,
        user_id: str,
        ai_prompt: Optional[str] = None
    ) -> str:
        """Generate a contextual health response using OpenAI LLM with user-specific chat summary."""
        with trace(name="generate_contextual_health_response"):
            try:
                system_prompt_embedding = await ChatUtils.get_system_prompt_embedding(user_id)
                chat_summary = await ChatService.get_user_chat_summary(user_id)
                memorized_data = await ChatService.get_memorized_data(user_id)
                retrieved_context = ChatService.get_retrieval_context(user_id, prompt)
                context_text = "\n".join([doc.page_content for doc in retrieved_context])

                system_message = f"""
                    {system_prompt_embedding}

                    --- Retrieved Context ---
                    {context_text}

                    --- Memorized Data ---
                    {memorized_data}

                    --- Chat Summary ---
                    {chat_summary}
                """

                response = llm.invoke([
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": prompt}
                ])

                await ChatService.store_message(user_id, prompt, is_user=True)
                await ChatService.store_message(user_id, response.content, is_user=False)

                return response.content

            except Exception as e:
                print(f"Error generating response: {str(e)}")
                return "I apologize, but I'm having trouble processing your request right now. Please try again later."
            
    async def generate_memory_response(
        prompt: str,
        user_id: str,
        lang: str = "en",
        ai_prompt: Optional[str] = None
    ) -> str:
        """Generate a memory response using OpenAI LLM with user-specific chat summary."""
        with trace(name="generate_memory_response"):
            try:
                system_message = f"{MEMORY_ASSISTANT_PROMPT}\n{prompt}\n{lang}"

                response = llm.invoke([
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": prompt}
                ])

                print(response)
                await ChatService.store_memorized_data(user_id, response.content)

                return response.content

            except Exception as e:
                print(f"Error generating response: {str(e)}")
                return "I apologize, but I'm having trouble processing your request right now. Please try again later."
            
            
    # def generate_rag_food_response(food_input: str):
    #     """
    #     Handles multiple food inputs.
    #     Searches for food data in Supabase.
    #     If not found, generates a response using AI, then stores it.
    #     """
    #     food_names = extract_food_names(food_input)  # Extract food names
    #     retrieved_foods = search_foods_in_supabase(food_names)

    #     final_results = {}

    #     for food_name, food_data in retrieved_foods.items():
    #         if food_data:
    #             # If found in Supabase, return structured response
    #             final_results[food_name] = {
    #                 "name": food_data["name"],
    #                 "calories": json.loads(food_data["nutrition"])["calories"],
    #                 "protein": json.loads(food_data["nutrition"])["protein"],
    #                 "carbs": json.loads(food_data["nutrition"])["carbs"],
    #                 "fat": json.loads(food_data["nutrition"])["fat"],
    #             }
    #         else:
    #             # If not found, generate AI-based response and store it
    #             print(f"⚠️ {food_name} not found. Generating AI-based nutritional info.")

    #             ai_prompt = f"""
    #             Provide a structured nutritional breakdown for the food item '{food_name}'.
    #             Include calories, protein, carbohydrates, and fat.
    #             Return the response in JSON format:
    #             {{
    #                 "name": "{food_name}",
    #                 "calories": <calories>,
    #                 "protein": <protein>,
    #                 "carbs": <carbs>,
    #                 "fat": <fat>
    #             }}
    #             """
    #             ai_response = llm.invoke(ai_prompt)

    #             try:
    #                 parsed_data = json.loads(extract_json(ai_response.content))

    #                 # Store AI-generated data in Supabase
    #                 store_food_in_supabase(
    #                     food_name=parsed_data["name"],
    #                     nutrition_data={
    #                         "calories": parsed_data["calories"],
    #                         "protein": parsed_data["protein"],
    #                         "carbs": parsed_data["carbs"],
    #                         "fat": parsed_data["fat"],
    #                     },
    #                 )

    #                 final_results[food_name] = parsed_data  # Add new data to results

    #             except json.JSONDecodeError as e:
    #                 print(
    #                     f"🚨 Failed to parse AI response for {food_name}: {ai_response.content}"
    #                 )
    #                 final_results[food_name] = None

    #     return final_results