import json
import asyncio
from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from ai_backend.prompts.long_term_memory_parser import LONG_TERM_MEMORY_PARSER_TEMPLATE
from ai_backend.prompts.memory_assistant import MEMORY_ASSISTANT_PROMPT
from ai_backend.prompts.main_chat_template import MAIN_CHAT_PROMPT_TEMPLATE
from ai_backend.services.chat_service import ChatService
from ai_backend.utils.chat_utils import ChatUtils
from ai_backend.config import OPENAI_API_KEY
from typing import  Optional, List, Dict, Any
from langsmith import trace
from langchain_openai import ChatOpenAI
from langchain.chains import LLMChain
from langchain_core.output_parsers import JsonOutputParser
from langchain.prompts import PromptTemplate
from langchain.memory import ConversationSummaryBufferMemory
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage # For loading history

# Initialize OpenAI LLM
llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5, api_key=OPENAI_API_KEY)

# Store chat histories by user_id

class LLMService:
    def __init__(self):
        # Define the output parser for the memory chain
        self.memory_chain_output_parser = JsonOutputParser()

        # Initialize the memory_chain
        self.memory_chain = LLMChain(
            llm=llm,
            prompt=LONG_TERM_MEMORY_PARSER_TEMPLATE,
            output_parser=self.memory_chain_output_parser,
            verbose=True
        )

        # 2. Memory for the main conversation
        # This memory will be loaded per-request in generate_contextual_health_response
        self.main_conversation_memory = ConversationSummaryBufferMemory(
            llm=llm, # LLM for summarization
            max_token_limit=600, # Keeps N recent messages in buffer before summarizing
            memory_key="chat_history", # Key in the prompt
            input_key="user_input",    # Key for user's actual input
            output_key="ai_response",  # Key for AI's response (Langchain uses this internally)
            return_messages=True
        )

        self.main_chat_chain = LLMChain(
            llm=llm,
            prompt=MAIN_CHAT_PROMPT_TEMPLATE,
            memory=self.main_conversation_memory,
            output_key="ai_response", 
            verbose=True
        )

    async def process_input_for_long_term_memory(self, user_id: str, user_input: str) -> None:
        """
        Analyzes user input to identify and store long-term health facts using LLMChain.
        """
        with trace(name="process_input_for_long_term_memory_chain"):
            print(f"DEBUG: In process_input_for_long_term_memory for user_id: {user_id}")
            print(f"DEBUG: Value of user_input to be passed: '{user_input}'")
            print(f"DEBUG: Type of user_input: {type(user_input)}")
            try:
                chain_input = {"user_input": user_input}
                chain_response = self.memory_chain.invoke(chain_input) 
                
                parsed_llm_output = chain_response.get('text') if isinstance(chain_response.get('text'), dict) else json.loads(chain_response.get('text','{}'))

                print(f"Memory Chain LLM Output for user {user_id}: {parsed_llm_output}")

                if parsed_llm_output.get("is_long_term_memory") and parsed_llm_output.get("insights"):
                    insights_to_store = {"insights": parsed_llm_output["insights"]}
                    await ChatService.store_memorized_data(user_id, json.dumps(insights_to_store))
                    print(f"Stored long-term memory for user {user_id}: {insights_to_store}")
                else:
                    print(f"No long-term memory identified or extracted for user {user_id} from input: '{user_input}'")

            except json.JSONDecodeError as e:
                print(f"Error decoding JSON from memory_chain LLM response: {str(e)}. Raw response: {chain_response}")
            except Exception as e:
                print(f"Error in process_input_for_long_term_memory_chain for user {user_id}: {str(e)}")
    
    async def _load_history_into_memory(self, user_id: str):
        """Helper to fetch history from ChatService and load into main_conversation_memory."""
        self.main_conversation_memory.chat_memory.clear() # Clear previous user's history
        
        history: List[Dict[str, Any]] = await ChatService.get_chat_history(user_id, limit=50) # Get more for summary
        # Load messages in chronological order for the memory
        for msg in reversed(history): # get_chat_history returns newest first
            if msg.get('is_user'):
                self.main_conversation_memory.chat_memory.add_user_message(msg['message'])
            else:
                self.main_conversation_memory.chat_memory.add_ai_message(msg['message'])

    async def generate_contextual_health_response(
        self,
        prompt: str,
        user_id: str,
        ai_prompt: Optional[str] = None
    ) -> str:
        """Generate a contextual health response using the main LLMChain with ConversationSummaryBufferMemory."""
        with trace(name="generate_contextual_health_response_v2"):
            try:
                asyncio.create_task(self.process_input_for_long_term_memory(user_id, prompt))

                await self._load_history_into_memory(user_id)

                system_overview_text = HEALTH_ASSISTANT_PROMPT 

                memorized_data = await ChatService.get_memorized_data(user_id)

                persistent_health_data_str = json.dumps(memorized_data, indent=2) if memorized_data else "{}"

                retrieved_context_docs = ChatService.get_retrieval_context(user_id, prompt)
                rag_context_text = "\n".join([doc.page_content for doc in retrieved_context_docs])
                if not rag_context_text:
                    rag_context_text = "No specific information retrieved from knowledge base for this query."

                chain_inputs = {
                    "system_overview": system_overview_text,
                    "retrieved_rag_context": rag_context_text,
                    "persistent_health_data": persistent_health_data_str,
                    "user_input": prompt
                }
                
                response = await self.main_chat_chain.ainvoke(chain_inputs)
                # The AI response should now be under the 'ai_response' key directly
                ai_response_content = response.get('ai_response', "I'm sorry, I encountered an issue generating a response.")

                asyncio.create_task(ChatService.store_message(user_id, prompt, is_user=True))
                asyncio.create_task(ChatService.store_message(user_id, ai_response_content, is_user=False))

                return ai_response_content
            
            except Exception as e:
                print(f"Error in generate_contextual_health_response_v2 for user {user_id}: {str(e)}")
                return "I apologize, but I'm having trouble processing your request right now. Please try again later."
            
    async def generate_memory_response(
        self,
        prompt: str,
        user_id: str,
        lang: str = "en",
        ai_prompt: Optional[str] = None
    ) -> str:
        """Generate a memory response using OpenAI LLM with user-specific chat summary."""
        with trace(name="generate_memory_response"):
            try:
                system_message_for_memory_llm = f"{MEMORY_ASSISTANT_PROMPT}\nLanguage: {lang}"

                # Direct LLM call, does not use the LLMChain's memory by default
                response = await llm.ainvoke([ # Assuming llm.ainvoke is available
                    SystemMessage(content=system_message_for_memory_llm),
                    HumanMessage(content=prompt)
                ])
                
                ai_response_content = response.content if hasattr(response, 'content') else str(response)

                # This stores the direct output of the MEMORY_ASSISTANT_PROMPT
                # to the 'memorized_data' field via ChatService.store_memorized_data
                # This is different from the long-term memory parsing chain.
                await ChatService.store_memorized_data(user_id, ai_response_content)

                return ai_response_content

            except Exception as e:
                print(f"Error generating memory response: {str(e)}")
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