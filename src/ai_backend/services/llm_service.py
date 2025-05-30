import datetime
import json
import asyncio
import functools
from ai_backend.graphs.conversation_graph import ConversationGraphState, call_llm_node, prepare_and_add_user_message_node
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
from langchain_core.output_parsers import JsonOutputParser, StrOutputParser
from langchain_core.runnables import RunnablePassthrough, RunnableLambda
from langchain.memory import ConversationSummaryBufferMemory
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langgraph.graph import StateGraph, START, END
from langchain_core.runnables import RunnableConfig
from ai_backend.prompts.body_simulator import BODY_SIMULATOR_PROMPT



class LLMService:
    def __init__(self):
        self.fast_llm = ChatOpenAI(model_name="gpt-4o-mini", temperature=0.5, api_key=OPENAI_API_KEY, streaming=True)
        self.streaming_llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5, api_key=OPENAI_API_KEY, streaming=True)
        self.non_streaming_llm = ChatOpenAI(model_name="gpt-4o", temperature=0.5, api_key=OPENAI_API_KEY, streaming=False)

        self.memory_chain_output_parser = JsonOutputParser()
        self.memory_chain = LONG_TERM_MEMORY_PARSER_TEMPLATE | self.non_streaming_llm | self.memory_chain_output_parser
        
        self.fast_feedback_rag_chain = FAST_FEEDBACK_RAG_PROMPT_TEMPLATE | self.fast_llm | StrOutputParser()
        self.main_chat_llm_chain = MAIN_CHAT_PROMPT_TEMPLATE | self.streaming_llm | StrOutputParser()

        workflow = StateGraph(ConversationGraphState)
        workflow.add_node("prepare_and_add_user_message", prepare_and_add_user_message_node)
        bound_call_llm_node = functools.partial(call_llm_node, main_chat_llm_chain=self.main_chat_llm_chain)
        workflow.add_node("call_llm", bound_call_llm_node)
        workflow.set_entry_point("prepare_and_add_user_message")
        workflow.add_edge(START, "prepare_and_add_user_message")
        workflow.add_edge("prepare_and_add_user_message", "call_llm")
        workflow.add_edge("call_llm", END)
        self.conversational_graph = workflow.compile()

        self.body_simulator_parser = JsonOutputParser()
        self.body_simulator_runnable = BODY_SIMULATOR_PROMPT | self.non_streaming_llm | self.body_simulator_parser



    async def process_input_for_long_term_memory(self, user_id: str, user_input: str) -> None:
        """
        Analyzes user input to identify and store long-term health facts using LLMChain.
        """
        with trace(name="process_input_for_long_term_memory_chain"):
            print(f"DEBUG: In process_input_for_long_term_memory for user_id: {user_id}")
            print(f"DEBUG: Value of user_input to be passed: '{user_input}'")
            print(f"DEBUG: Type of user_input: {type(user_input)}")

            current_timestamp = datetime.now()
            try:
                chain_input = {"user_input": user_input, "timestamp": current_timestamp}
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


    async def generate_body_simulator_update(
        self,
        user_id: str,
        user_input: str,
        gender: Optional[str] = None,
        birth_year: Optional[int] = None,
        height_cm: Optional[int] = None,
        weight_kg: Optional[float] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Generates an updated body simulator state based on user input, time elapsed,
        and memorized health context.
        """
        with trace(name="generate_body_simulator_update"):
            try:
                current_time = datetime.datetime.now(datetime.timezone.utc)
                
                prior_state_data = await ChatService.get_body_simulator_state(user_id)
                
                previous_simulator_state_str = "{}"
                time_since_last_update_str = "No previous update."

                if prior_state_data and prior_state_data.get('state') and prior_state_data.get('last_updated_at'):
                    previous_simulator_state = prior_state_data['state']
                    last_updated_at = prior_state_data['last_updated_at']
                    
                    if last_updated_at.tzinfo is None:
                        last_updated_at = last_updated_at.replace(tzinfo=datetime.timezone.utc)
                        
                    time_elapsed = current_time - last_updated_at
                    time_since_last_update_str = str(time_elapsed)
                    previous_simulator_state_str = json.dumps(previous_simulator_state, indent=2)
                else:
                    print(f"No prior body simulator state found for user {user_id}. Will generate initial state.")


                memorized_data = await ChatService.get_memorized_data(user_id)
                persistent_health_data_str = json.dumps(memorized_data, indent=2) if memorized_data else "{}"

                simulator_input = {
                    "user_event_description": user_input,
                    "current_utc_time": current_time.isoformat(),
                    "time_since_last_update": time_since_last_update_str,
                    "previous_body_state_json": previous_simulator_state_str,
                    "user_memorized_context_json": persistent_health_data_str,
                    "user_gender": gender or "Not specified",
                    "user_birth_year": birth_year or "Not specified",
                    "user_height_cm": height_cm or "Not specified",
                    "user_weight_kg": weight_kg or "Not specified",
                }
                
                print(f"DEBUG: Body Simulator Input for user {user_id}: {json.dumps(simulator_input, indent=2)}")

                new_body_state_json = await self.body_simulator_runnable.ainvoke(simulator_input)
                
                print(f"DEBUG: Raw LLM Output for Body Simulator (user {user_id}): {new_body_state_json}")

                if not isinstance(new_body_state_json, dict):
                    print(f"Error: Body simulator LLM did not return a valid JSON object for user {user_id}. Output: {new_body_state_json}")
                    if isinstance(new_body_state_json, str):
                        try:
                            new_body_state_json = json.loads(new_body_state_json)
                        except json.JSONDecodeError:
                             print(f"Error: Failed to parse string output from body simulator LLM as JSON for user {user_id}.")
                             return None
                    else:
                        return None


                await ChatService.store_body_simulator_state(user_id, new_body_state_json, current_time)
                print(f"Stored new body simulator state for user {user_id} at {current_time.isoformat()}")

                return new_body_state_json

            except Exception as e:
                print(f"Error in generate_body_simulator_update for user {user_id}: {str(e)}")
                return None


    async def generate_contextual_health_response(
        self,
        prompt: str,
        user_id: str,
    ) -> AsyncIterator[str]:
        """Generate a contextual health response using the main LLMChain with ConversationSummaryBufferMemory."""
        with trace(name="generate_contextual_health_response_v2"):
            try:
                history_from_db: List[Dict[str, Any]] = await ChatService.get_chat_history(user_id, limit=50)
                initial_messages: List[BaseMessage] = []
                for msg in reversed(history_from_db):
                    if msg.get('is_user'):
                        initial_messages.append(HumanMessage(content=msg['message']))
                    else:
                        initial_messages.append(AIMessage(content=msg['message']))

                system_overview_text = HEALTH_ASSISTANT_PROMPT 
                memorized_data = await ChatService.get_memorized_data(user_id)
                persistent_health_data_str = json.dumps(memorized_data, indent=2) if memorized_data else "{}"
                retrieved_context_docs = ChatService.get_retrieval_context(user_id, prompt)
                rag_context_text = "\n".join([doc.page_content for doc in retrieved_context_docs])
                if not rag_context_text:
                    rag_context_text = "No specific information retrieved from knowledge base for this query."

                initial_graph_state: ConversationGraphState = {
                    "messages": initial_messages,
                    "user_input": prompt,
                    "system_overview": system_overview_text,
                    "retrieved_rag_context": rag_context_text,
                    "persistent_health_data": persistent_health_data_str,
                    "current_ai_response": "" 
                }

                config = RunnableConfig(configurable={"user_id": user_id}, recursion_limit=50)

                accumulated_final_ai_response = ""

                async for event in self.conversational_graph.astream_events(initial_graph_state, config=config, version="v1"):
                    kind = event["event"]
                    if kind == "on_chain_stream": 
                        chunk = event["data"]["chunk"]
                        if isinstance(chunk, str):
                            yield chunk
                            accumulated_final_ai_response += chunk

                asyncio.create_task(self.process_input_for_long_term_memory(user_id, prompt))
                asyncio.create_task(ChatService.store_message(user_id, prompt, is_user=True))
                asyncio.create_task(ChatService.store_message(user_id, accumulated_final_ai_response, is_user=False))

                if not accumulated_final_ai_response: 
                 print(f"Warning: No AI response was accumulated for user {user_id} on prompt: {prompt}")
                 pass
            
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