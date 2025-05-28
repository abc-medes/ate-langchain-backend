import datetime
import json
import asyncio
import traceback
from ai_backend.prompts.fast_feedback import FAST_FEEDBACK_RAG_PROMPT_TEMPLATE
from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from ai_backend.prompts.long_term_memory_parser import LONG_TERM_MEMORY_PARSER_TEMPLATE
from ai_backend.prompts.memory_assistant import MEMORY_ASSISTANT_PROMPT
from ai_backend.prompts.main_chat_template import MAIN_CHAT_PROMPT_TEMPLATE
from ai_backend.services.chat_service import ChatService
from ai_backend.utils.chat_utils import ChatUtils
from ai_backend.config import OPENAI_API_KEY
from typing import  AsyncIterator, Optional, List, Dict, Any
from langsmith import trace
from langchain_openai import ChatOpenAI
from langchain.chains import LLMChain
from langchain_core.output_parsers import JsonOutputParser, StrOutputParser
from langchain_core.runnables import RunnablePassthrough, RunnableLambda
from langchain.prompts import PromptTemplate
from langchain.memory import ConversationSummaryBufferMemory
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage # For loading history

# Initialize OpenAI LLM
llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5, api_key=OPENAI_API_KEY)

# Store chat histories by user_id

class LLMService:
    def __init__(self):
        self.fast_llm = ChatOpenAI(model_name="gpt-4o-mini", temperature=0.5, api_key=OPENAI_API_KEY, streaming=True)
        self.streaming_llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5, api_key=OPENAI_API_KEY, streaming=True)
        self.non_streaming_llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5, api_key=OPENAI_API_KEY, streaming=False)

        # Define the output parser for the memory chain
        self.memory_chain_output_parser = JsonOutputParser()

        self.memory_chain = LONG_TERM_MEMORY_PARSER_TEMPLATE | self.non_streaming_llm | self.memory_chain_output_parser
        
        # Initialize the fast_feedback_rag_chain using RunnableSequence syntax
        self.fast_feedback_rag_chain = FAST_FEEDBACK_RAG_PROMPT_TEMPLATE | self.fast_llm | StrOutputParser()

    async def process_input_for_long_term_memory(self, user_id: str, user_input: str, timestamp: datetime.datetime) -> None:
        """
        Analyzes user input to identify and store long-term health facts using LLMChain.
        """
        with trace(name="process_input_for_long_term_memory_chain"):
            print(f"DEBUG: In process_input_for_long_term_memory for user_id: {user_id}")
            print(f"DEBUG: Value of user_input to be passed: '{user_input}'")
            print(f"DEBUG: Type of user_input: {type(user_input)}")
            try:
                chain_input = {"user_input": user_input, "timestamp": timestamp}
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


    async def generate_contextual_health_response(
        self,
        prompt: str,
        user_id: str,
    ) -> AsyncIterator[str]:
        """Generate a contextual health response using the main LLMChain with ConversationSummaryBufferMemory."""
        with trace(name="generate_contextual_health_response_v2"):
            try:
                request_specific_memory = ConversationSummaryBufferMemory(
                        llm=self.non_streaming_llm, 
                        max_token_limit=600,
                        memory_key="chat_history",
                        input_key="user_input", 
                        output_key="ai_response", 
                        return_messages=True
                    )
    
                history: List[Dict[str, Any]] = await ChatService.get_chat_history(user_id, limit=50)
                for msg in reversed(history):
                    if msg.get('is_user'):
                        request_specific_memory.chat_memory.add_user_message(msg['message'])
                    else:
                        request_specific_memory.chat_memory.add_ai_message(msg['message'])

                system_overview_text = HEALTH_ASSISTANT_PROMPT 
                memorized_data = await ChatService.get_memorized_data(user_id)
                persistent_health_data_str = json.dumps(memorized_data, indent=2) if memorized_data else "{}"
                retrieved_context_docs = ChatService.get_retrieval_context(user_id, prompt)
                rag_context_text = "\n".join([doc.page_content for doc in retrieved_context_docs])
                if not rag_context_text:
                    rag_context_text = "No specific information retrieved from knowledge base for this query."

                chain_invoke_inputs = {
                    "system_overview": system_overview_text,
                    "retrieved_rag_context": rag_context_text,
                    "persistent_health_data": persistent_health_data_str,
                    "user_input": prompt,
                }

                main_chat_runnable_chain = (
                    RunnablePassthrough.assign(
                        chat_history=RunnableLambda(
                            lambda inputs_dict: request_specific_memory.load_memory_variables(inputs_dict).get("chat_history")
                        )
                    )
                    | MAIN_CHAT_PROMPT_TEMPLATE
                    | self.fast_llm 
                    | StrOutputParser()
                )

                accumulated_response_content = ""

                async for chunk in main_chat_runnable_chain.astream(chain_invoke_inputs):
                    yield chunk
                    accumulated_response_content += chunk

                await request_specific_memory.asave_context(
                    inputs={"user_input": prompt},
                    outputs={"ai_response": accumulated_response_content}
                )

                asyncio.create_task(self.process_input_for_long_term_memory(user_id, prompt))
                asyncio.create_task(ChatService.store_message(user_id, prompt, timestamp=datetime.now(), is_user=True))
                asyncio.create_task(ChatService.store_message(user_id, accumulated_response_content, timestamp=datetime.now(), is_user=False))
            
            except Exception as e:
                print(f"Error in stream_main_response_with_interactive_logic for user {user_id}: {str(e)}")
                # traceback.print_exc()
                yield "I apologize, but I'm having trouble processing your request right now."
            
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