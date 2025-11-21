import datetime
import json
import asyncio
import functools
import time
import redis

from ai_backend.graphs.conversation_graph import ConversationGraphState, call_llm_node, prepare_and_add_user_message_node
from ai_backend.models.chat_model import ChatMessage, ChatMessageDTO
from ai_backend.models.tracking_question_models import TrackingQuestionBatch
from ai_backend.prompts.ai_settings import AI_SETTINGS_PROMPT_TEMPLATE
from ai_backend.prompts.chat_divider import CHAT_DIVIDER_PROMPT_TEMPLATE
from ai_backend.prompts.fast_feedback import FAST_FEEDBACK_RAG_PROMPT_TEMPLATE
from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from ai_backend.prompts.long_term_memory_parser import LONG_TERM_MEMORY_PARSER_TEMPLATE
from ai_backend.prompts.main_chat_template import CLASSIFICATION_GUIDES, MAIN_CHAT_PROMPT_TEMPLATE
from ai_backend.prompts.body_simulator import BODY_SIMULATOR_PROMPT_TEMPLATE
from ai_backend.prompts.question_generator import TRACKING_QUESTION_GENERATOR_PROMPT_TEMPLATE
from ai_backend.prompts.question_tagifier import QUESTION_TAGIFIER_PROMPT_TEMPLATE
from ai_backend.prompts.settings_or_memory_router import SETTINGS_OR_MEMORY_ROUTER_PROMPT_TEMPLATE
from ai_backend.prompts.systom_analysis import SYMPTOM_ANALYSIS_PROMPT_TEMPLATE
from ai_backend.redis.snapshot import get_snapshot, set_snapshot
from ai_backend.redis.event_queue import add_event
from ai_backend.services.question_catalog_service import QuestionCatalogService
from ai_backend.services.user_question_binding_service import UserQuestionBindingService
from ai_backend.utils.chat_utils import ChatUtils
from ai_backend.config import OPENAI_API_KEY
from typing import  AsyncIterator, Optional, List, Dict, Any
from langsmith import trace
from langchain_openai import ChatOpenAI
from langchain_core.output_parsers import JsonOutputParser, StrOutputParser
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph import StateGraph, START, END
from langchain_core.runnables import RunnableConfig
from ai_backend.services.insights_service import InsightService
from ai_backend.services.setting_service import SettingService
from ai_backend.models.response_model import (
    SettingsOrMemoryResponse, 
    AISettingsResponse, 
    LongTermMemoryResponse, 
    IgnoredResponse, 
    ErrorResponse
)


class LLMService:
    def __init__(self, body_simulator_service, chat_service, profile_service, setting_service, insights_service, product_recommend_service, question_catalog_service, user_question_binding_service):

        self.body_simulator_service = body_simulator_service
        self.chat_service = chat_service
        self.profile_service = profile_service
        self.setting_service = setting_service
        self.insights_service = insights_service
        self.product_recommend_service = product_recommend_service
        self.question_catalog_service = question_catalog_service
        self.user_question_binding_service = user_question_binding_service
        
        self.fast_llm = ChatOpenAI(model_name="gpt-5-nano", api_key=OPENAI_API_KEY, streaming=True)
        self.streaming_llm = ChatOpenAI(model_name="gpt-5-nano", api_key=OPENAI_API_KEY, streaming=True)
        self.non_streaming_llm = ChatOpenAI(model_name="gpt-5-nano", api_key=OPENAI_API_KEY, streaming=False)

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
        self.session_history_cache: Dict[str, List[Dict[str, Any]]] = {}
        self.session_history_cache_limit = 12
        self._session_history_lock = asyncio.Lock()

        # ── 🆕  빠르고 저렴한 분류용 LLM + 체인 ----------------------------
        self.classifier_llm = ChatOpenAI(
            model_name="gpt-5-nano",
            api_key=OPENAI_API_KEY, streaming=False
        )
        self.classifier_output_parser = JsonOutputParser()
        self.chat_divider_chain = (
            CHAT_DIVIDER_PROMPT_TEMPLATE
            | self.classifier_llm
            | self.classifier_output_parser
        )
        # ------------------------------------------------------------------

        # ── 🆕  빠르고 저렴한 분석용 LLM + 체인 ----------------------------------
        self.cheap_llm = ChatOpenAI(
            model_name="gpt-5-nano",
            api_key=OPENAI_API_KEY,
            streaming=False,
        )
        self.symptom_analysis_parser = JsonOutputParser()
        self.symptom_analysis_chain = (
            SYMPTOM_ANALYSIS_PROMPT_TEMPLATE
            | self.cheap_llm
            | self.symptom_analysis_parser
        )
        # ------------------------------------------------------------------
        
        # -- 🆕  Body Simulator LLM + 체인 ----------------------------------
        self.body_simulator_parser = JsonOutputParser()
        self.body_simulator_runnable = (
            BODY_SIMULATOR_PROMPT_TEMPLATE 
            | self.non_streaming_llm 
            | self.body_simulator_parser
        )
        # ------------------------------------------------------------------



        # -- ��  AI Settings LLM + 체인 ----------------------------------
        self.settings_or_memory_router_chain = (
            SETTINGS_OR_MEMORY_ROUTER_PROMPT_TEMPLATE
            | self.classifier_llm
            | self.classifier_output_parser
        )

        self.ai_settings_output_parser = JsonOutputParser()
        self.ai_settings_chain = (
            AI_SETTINGS_PROMPT_TEMPLATE
            | self.non_streaming_llm
            | self.ai_settings_output_parser
        )
        # ------------------------------------------------------------------

        # -- ��  AI Question Generator LLM + 체인 ---------------------------
        self.tracking_questions_chain = (
            TRACKING_QUESTION_GENERATOR_PROMPT_TEMPLATE
            | self.non_streaming_llm
            | StrOutputParser()
        )

        self.tagifier_output_parser = JsonOutputParser()
        self.question_tagifier_chain = (
            QUESTION_TAGIFIER_PROMPT_TEMPLATE
            | self.classifier_llm
            | self.tagifier_output_parser
        )
        # ------------------------------------------------------------------
    
    def set_insights_service(self, svc: InsightService) -> None:
        self.insights_service = svc

    def set_setting_service(self, svc: SettingService) -> None:
        self.setting_service = svc

    async def process_input_for_long_term_memory(self, user_id: str, user_input: str, local_timestamp_str: Optional[str] = None, language: str = "en") -> Dict[str, Any]:
        """
        Analyzes user input to identify and store long-term health facts using LLMChain.
        """
        with trace(name="process_input_for_long_term_memory_chain"):
            current_timestamp = datetime.datetime.now(datetime.timezone.utc)
            local_timestamp = datetime.datetime.fromisoformat(local_timestamp_str) if local_timestamp_str else current_timestamp
            parsed_llm_output = {} # Initialize to ensure it has a value
            raw_chain_response_for_debug = None # Initialize for logging in case of error

            try:
                chain_input = {"local_timestamp_str": local_timestamp_str, "user_input": user_input, "utc_timestamp": current_timestamp.isoformat(), "language": language}
                chain_response = self.memory_chain.invoke(chain_input)
                raw_chain_response_for_debug = chain_response # Store for debugging
                

                if isinstance(chain_response, dict):
                    parsed_llm_output = chain_response
                elif isinstance(chain_response, str):
                    try:
                        parsed_llm_output = json.loads(chain_response)
                    except json.JSONDecodeError as e:
                        print(f"Error decoding string from chain_response as JSON: {str(e)}. String was: {chain_response}")
                        parsed_llm_output = {} 
                else:
                    print(f"Warning: Unexpected type from memory_chain for user {user_id}. Type: {type(chain_response)}. Value: {chain_response}")
                    parsed_llm_output = {}

                if parsed_llm_output.get("is_long_term_memory") and parsed_llm_output.get("insights"):
                    insights_to_store = {"insights": parsed_llm_output["insights"], "local_timestamp": local_timestamp.isoformat()}
                    stored_metrics = await self.chat_service.store_long_term_health_data(user_id,insights_to_store)

                    print(f"Stored long-term memory for user {user_id}: {insights_to_store}")

                    asyncio.create_task(self.initialize_body_simulator_for_user(user_id, local_timestamp_str))
                    return stored_metrics
                else:
                    print(f"No long-term memory identified or extracted for user {user_id} from input: '{user_input}'. Parsed output: {parsed_llm_output}")
                    return {}
                

            except json.JSONDecodeError as e:
                print(f"Error decoding JSON from memory_chain LLM response: {str(e)}. Raw response: {raw_chain_response_for_debug}")
                return {"error": str(e), "stored": False}
            except Exception as e:
                print(f"Error in process_input_for_long_term_memory_chain for user {user_id}: {str(e)}. Raw response: {raw_chain_response_for_debug}")
                return {"error": str(e), "stored": False}

    async def initialize_body_simulator_for_user(
    self,
    user_id: str,
    local_timestamp_str: Optional[str],
        language: str = "en",
    ) -> Optional[Dict[str, Any]]:
        """
        Initializes the very first body state for a user based on their onboarding data.
        This should be called once after the user completes onboarding.
        """
        with trace(name="initialize_body_simulator_for_user"):
            try:
                current_time_utc = datetime.datetime.now(datetime.timezone.utc)
                local_timestamp = datetime.datetime.fromisoformat(local_timestamp_str).isoformat() if local_timestamp_str else current_time_utc.isoformat()

                # During initialization, there's no memorized data yet, so use empty dict
                data_for_prompt_template = {
                    "user_event_description": "Initial state generation based on onboarding profile.",
                    "current_local_time": current_time_utc.isoformat(),
                    "current_utc_time": local_timestamp,
                    "language": language,
                    "body_simulator_data": "null",
                    "health_metrics": json.dumps({}),
                    "should_initialize_body_simulator": True
                }

                print(f"DEBUG: Initializing Body Simulator for user {user_id}")
                initial_body_state_json = await self.body_simulator_runnable.ainvoke(data_for_prompt_template)

                if not isinstance(initial_body_state_json, dict):
                    print(f"Error: Body simulator LLM did not return a valid JSON for initialization for user {user_id}.")
                    if isinstance(initial_body_state_json, str):
                        try:
                            initial_body_state_json = json.loads(initial_body_state_json)
                          
                        except json.JSONDecodeError:
                            print(f"Error: Failed to parse string output from body simulator LLM as JSON for user {user_id}.")
                            return None
                    else:
                        return None
                
                # Check if LLM returned wrong format (body state directly instead of initialization format)
                # If it has organ keys like "Brain", "Heart" but not "baseline_state", wrap it
                organ_keys = {"Brain", "Heart", "Lungs", "Liver", "Stomach", "Intestines", "Kidneys", "Endocrine", "Nervous"}
                has_organ_keys = any(key in initial_body_state_json for key in organ_keys)
                
                if "baseline_state" not in initial_body_state_json and has_organ_keys:
                    print(f"Warning: LLM returned body state format instead of initialization format. Wrapping with default recovery rates for user {user_id}.")
                    print(f"Response keys: {list(initial_body_state_json.keys())}")
                    body_state = initial_body_state_json
                    # Generate default recovery rates based on the body state structure
                    default_recovery_rates = {}
                    for organ_name, metrics in body_state.items():
                        if isinstance(metrics, dict):
                            default_recovery_rates[organ_name] = {}
                            for metric_name in metrics.keys():
                                # Default recovery rates (per hour)
                                if "stress" in metric_name.lower() or "cortisol" in metric_name.lower():
                                    default_recovery_rates[organ_name][metric_name] = -1.5
                                elif "serotonin" in metric_name.lower() or "mood" in metric_name.lower():
                                    default_recovery_rates[organ_name][metric_name] = 0.5
                                elif "bloodSugar" in metric_name.lower() or "blood_sugar" in metric_name.lower():
                                    default_recovery_rates[organ_name][metric_name] = -2.0
                                elif "alcohol" in metric_name.lower():
                                    default_recovery_rates[organ_name][metric_name] = -2.0
                                elif "hydration" in metric_name.lower():
                                    default_recovery_rates[organ_name][metric_name] = -1.0
                                elif "inflammation" in metric_name.lower():
                                    default_recovery_rates[organ_name][metric_name] = -0.3
                                else:
                                    default_recovery_rates[organ_name][metric_name] = 0.0
                    
                    initial_body_state_json = {
                        "baseline_state": body_state,
                        "recovery_rates": default_recovery_rates
                    }
                    print(f"Successfully wrapped body state with default recovery rates for user {user_id}")
                
                # Validate that required keys exist
                if "baseline_state" not in initial_body_state_json:
                    print(f"Error: Body simulator LLM response missing 'baseline_state' for user {user_id}. Response: {initial_body_state_json}")
                    return None
                
                if "recovery_rates" not in initial_body_state_json:
                    print(f"Error: Body simulator LLM response missing 'recovery_rates' for user {user_id}. Response: {initial_body_state_json}")
                    return None
                
                await self.profile_service.upsert_profile(
                    user_id, initial_body_state_json["baseline_state"], initial_body_state_json["recovery_rates"]
                )
                success = await self.body_simulator_service.initialize_user_body_state(
                    user_id, initial_body_state_json["baseline_state"], current_time_utc, local_timestamp_str
                )
                
                if success:
                    print(f"Successfully initialized and stored body state for user {user_id}")
                    asyncio.create_task(self.llm_generate_insights(user_id, initial_body_state_json["baseline_state"], {}, language=language))
                    return initial_body_state_json
                else:
                    print(f"Error: Failed to store initial body state for user {user_id}")
                    return None

            except Exception as e:
                print(f"Exception in initialize_body_simulator_for_user for user {user_id}: {str(e)}")
                return None


    async def generate_body_simulator_update(
        self,
        user_id: str,
        request: ChatMessage,
        redis_cli: redis.Redis,
        classification: Dict[str, Any],
        language: str = "en",
    ) -> Optional[Dict[str, Any]]:
        """
        Generates an updated body simulator state based on user input, time elapsed,
        and memorized health context.
        """
        with trace(name="generate_body_simulator_update"):
            try:
                current_time_utc = datetime.datetime.now(datetime.timezone.utc)
                local_timestamp = datetime.datetime.fromisoformat(request.client_local_timestamp_iso).isoformat() if request.client_local_timestamp_iso else current_time_utc.isoformat()
                
                if await ChatUtils.is_prompt_attack(request.message):
                    return "I apologize, but I'm having trouble processing your request right now."

                raw_health_metrics_from_db = await self.chat_service.get_memorized_data(user_id)
                if not isinstance(raw_health_metrics_from_db, dict): # Ensure it's a dict, default if not
                    print(f"Warning: get_memorized_data for user {user_id} did not return a dict. Using empty dict. Response: {raw_health_metrics_from_db}")
                    raw_health_metrics_from_db = {}
                health_metrics_for_prompt = json.dumps(raw_health_metrics_from_db, default=str)

                body_simulator_data = await self.body_simulator_service.get_user_body_state(user_id)
                if not isinstance(body_simulator_data, dict):
                    print(f"Warning: get_user_body_state for user {user_id} did not return a dict. Using empty dict. Response: {body_simulator_data}")
                    body_simulator_data = {}
                body_simulator_data_for_prompt = json.dumps(body_simulator_data, default=str)

                data_for_prompt_template = {
                    "user_event_description": request.message,
                    "current_local_time": local_timestamp,
                    "current_utc_time": current_time_utc.isoformat(),
                    "language": language,
                    "body_simulator_data": body_simulator_data_for_prompt,
                    "health_metrics": health_metrics_for_prompt,
                    "should_initialize_body_simulator": False
                }
                
                new_body_state_json = await self.body_simulator_runnable.ainvoke(data_for_prompt_template)
                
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
                
                    
                type = classification.get("type")
                        
                if type == "HABIT_UPDATE":
                    print(f"DEBUG: Storing user body state for user {user_id} with type {type}")
                    await self.body_simulator_service.store_user_body_state(user_id, new_body_state_json, request.session_id, request.client_local_timestamp_iso)
                if self.insights_service:
                        asyncio.create_task(
                            self.insights_service.generate_insights(
                                user_id=user_id,
                                body_state=new_body_state_json,
                                health_metrics=raw_health_metrics_from_db, 
                                language=language,
                            )
                        )
                elif type == "LIVE_EVENT":
                    print(f"DEBUG: Creating redis event for user {user_id} with type {type}")
                    asyncio.create_task(self.llm_generate_insights(user_id, new_body_state_json, raw_health_metrics_from_db, language=language))
                    asyncio.create_task(self.product_recommend_service.generate_recommendations(user_id, new_body_state_json, raw_health_metrics_from_db, language=language))
                    await self._create_redis_event(user_id, new_body_state_json, redis_cli, request.chat_offset)
                elif type == "EMOTIONAL_STATE":
                    print(f"DEBUG: Storing user body state for user {user_id} with type {type}")
                    await self.body_simulator_service.store_user_body_state(user_id, new_body_state_json, request.session_id, request.client_local_timestamp_iso)
                    if self.insights_service:
                        asyncio.create_task(
                            self.insights_service.generate_insights(
                                user_id=user_id,
                                body_state=new_body_state_json,
                                health_metrics=raw_health_metrics_from_db, 
                                language=language,
                            )
                        )
                elif type == "SYMPTOM_REPORT":
                    print(f"DEBUG: Analyzing symptom for user {user_id} with type {type}")
                    await self.llm_analyse_symptom(new_body_state_json, request.message, language=language)
                    asyncio.create_task(self.llm_generate_insights(user_id, new_body_state_json, raw_health_metrics_from_db, language=language))
                    asyncio.create_task(self.product_recommend_service.generate_recommendations(user_id, new_body_state_json, raw_health_metrics_from_db, language=language))

                    await self._create_redis_event(user_id, new_body_state_json, redis_cli, request.chat_offset)
                elif type == "ENVIRONMENTAL_CONTEXT":
                    print(f"DEBUG: Creating redis event for user {user_id} with type {type}")
                    asyncio.create_task(self.llm_generate_insights(user_id, new_body_state_json, raw_health_metrics_from_db, language=language))
                    asyncio.create_task(self.product_recommend_service.generate_recommendations(user_id, new_body_state_json, raw_health_metrics_from_db, language=language))
                    await self._create_redis_event(user_id, new_body_state_json, redis_cli, request.chat_offset)
                elif type == "AMBIGUOUS_INPUT":
                    pass

                return new_body_state_json

            except Exception as e:
                print(f"Error in generate_body_simulator_update for user {user_id}: {str(e)}")
                # import traceback 
                # traceback.print_exc()
                return None

    async def llm_analyse_symptom(
        self, body_state: Dict[str, Any], user_input: str, language: str = "en"
    ) -> Dict[str, Any]:
        """Run the Symptom-analysis LLM and return parsed JSON."""
        try:
            return await self.symptom_analysis_chain.ainvoke(
                {
                    "body_state_json": json.dumps(body_state, indent=2),
                    "user_input": user_input,
                    "language": language,
                }
            )
        except Exception as e:
            print(f"Symptom analysis error: {e}")
            return {"needs_follow_up": False, "analysis": [], "recommendations": []}
        
    async def llm_generate_insights(self, user_id: str, body_state: Dict[str, Any], health_metrics: Dict[str, Any], language: str = "en") -> None:
        """
        Generates insights for the user.
        """
        if self.insights_service:
            asyncio.create_task(
                self.insights_service.generate_insights(user_id, body_state, health_metrics, language=language)
            )
        else:
            print(f"Warning: Insights service not initialized for user {user_id}")

    async def _create_redis_event(self, user_id: str, new_body_state_json: Dict[str, Any], redis_cli: redis.Redis, chat_offset: int = 0) -> None:
        """
        Creates a Redis event for the user.
        """
        current_snapshot = get_snapshot(redis_cli, user_id)
        if current_snapshot and "body_state" in current_snapshot:
            current_body_state = current_snapshot["body_state"]
        else:
            current_body_state = None

        if current_body_state is None:
            db_row = await self.body_simulator_service.get_user_body_state(user_id)
            set_snapshot(redis_cli, user_id, db_row)
            if db_row and "body_state" in db_row:
                current_body_state = db_row["body_state"]

        print(f"DEBUG: New body state: {new_body_state_json}")
        
        events = self.body_simulator_service.extract_events_from_delta(current_body_state, new_body_state_json, offset_hours=chat_offset)
        for event in events:
            add_event(redis_cli, user_id, event)


    def _session_cache_key(self, user_id: str, session_id: Optional[str]) -> str:
        return f"{user_id}:{session_id or 'default'}"

    async def _get_or_load_session_history(
        self,
        user_id: str,
        session_id: Optional[str],
    ) -> List[Dict[str, Any]]:
        key = self._session_cache_key(user_id, session_id)
        cached = self.session_history_cache.get(key)
        if cached:
            return [dict(item) for item in cached]

        history_from_db = await self.chat_service.get_chat_history_for_session(
            user_id=user_id,
            session_id=session_id,
            limit=self.session_history_cache_limit,
        )

        chronological = list(reversed(history_from_db))
        trimmed: List[Dict[str, Any]] = []
        for entry in chronological[-self.session_history_cache_limit :]:
            message_text = entry.get("message")
            if not message_text:
                continue
            trimmed.append(
                {
                    "is_user": entry.get("is_user", False),
                    "message": message_text,
                }
            )

        async with self._session_history_lock:
            self.session_history_cache[key] = trimmed

        return [dict(item) for item in trimmed]

    async def _append_session_history_entries(
        self,
        user_id: str,
        session_id: Optional[str],
        entries: List[Dict[str, Any]],
    ) -> None:
        if not entries:
            return

        key = self._session_cache_key(user_id, session_id)
        async with self._session_history_lock:
            history = list(self.session_history_cache.get(key, []))
            for entry in entries:
                message_text = entry.get("message")
                if not message_text:
                    continue
                history.append(
                    {
                        "is_user": entry.get("is_user", False),
                        "message": message_text,
                    }
                )
            if len(history) > self.session_history_cache_limit:
                history = history[-self.session_history_cache_limit :]
            self.session_history_cache[key] = history



    async def generate_contextual_health_response(
        self,
        user_id: str,
        request: ChatMessage,
        classification: Dict[str, Any],
        language: str = "en",
    ) -> AsyncIterator[str]:
        """Generate a contextual health response using the main LLMChain with ConversationSummaryBufferMemory."""
        with trace(name="generate_contextual_health_response_v2"):
            try:
                current_time_utc = datetime.datetime.now(datetime.timezone.utc)
                input_type = classification.get("type", "AMBIGUOUS_INPUT")
                guide = CLASSIFICATION_GUIDES.get(input_type, "")

                prompt_attack = await ChatUtils.is_prompt_attack(request.message)
                if prompt_attack:
                    print("Prompt attack detected; request blocked.")
                    return

                history_records = await self._get_or_load_session_history(
                    user_id=user_id,
                    session_id=request.session_id,
                )

                initial_messages: List[ChatMessage] = []
                for msg in history_records:
                    message_text = msg.get("message")
                    if not message_text:
                        continue
                    if msg.get("is_user"):
                        initial_messages.append(HumanMessage(content=message_text))
                    else:
                        initial_messages.append(AIMessage(content=message_text))

                system_overview_text = HEALTH_ASSISTANT_PROMPT 
                memorized_data = await self.chat_service.get_memorized_data(user_id)
                persistent_health_data_str = json.dumps(memorized_data, indent=2) if memorized_data else "{}"

                initial_graph_state: ConversationGraphState = {
                    "messages": initial_messages,
                    "user_input": request.message,
                    "system_overview": system_overview_text,
                    "language": language,
                    "persistent_health_data": persistent_health_data_str,
                    "local_timestamp": request.client_local_timestamp_iso,
                    "event_time_offset": request.chat_offset,
                    "classification_type": input_type,
                    "classification_guide": guide,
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

                ai_text = (accumulated_final_ai_response or "").strip()
                print(f"QUESTION GENERATOR: DEBUG: AI_TEXT(len={len(ai_text)}): {ai_text}")

                async def tracking_pipeline():
                    try:
                        tag_inner = await self.llm_generate_question_tag(ai_text, language)
                        print(f"QUESTION GENERATOR: DEBUG: TAG: {tag_inner}")
                        if not tag_inner:
                            return
                        questions = await self.get_or_generate_tracking_by_tag(
                            user_id=user_id,
                            question_tag=tag_inner,
                            language=language,
                            max_questions="2",
                            options_per_question="3",
                            goal_focus=tag_inner,
                            session_id=request.session_id,
                            related_text=ai_text,
                            prefer_existing=False,
                        )
                        count = len(questions or [])
                        payload = {"event": "tracking_questions_ready", "tag": tag_inner, "count": count}
                        print(f"QUESTION GENERATOR: DEBUG: Tracking payload {payload}")
                    except Exception as tracking_error:
                        print(f"[tracking_pipeline] error: {tracking_error}")

                asyncio.create_task(tracking_pipeline())

                user_message_dto = ChatMessageDTO(
                    user_id=user_id,
                    session_id=request.session_id,
                    message=request.message,
                    is_user=True,
                    created_at=current_time_utc.isoformat(),
                    client_local_timestamp_iso=request.client_local_timestamp_iso,
                    chat_offset=request.chat_offset,
                )
                asyncio.create_task(self.chat_service.store_message(user_message_dto))

                ai_message_dto = ChatMessageDTO(
                    user_id=user_id,
                    session_id=request.session_id,
                    message=accumulated_final_ai_response,
                    is_user=False,
                    created_at=current_time_utc.isoformat(),
                    client_local_timestamp_iso=request.client_local_timestamp_iso,
                    chat_offset=None,
                )
                asyncio.create_task(self.chat_service.store_message(ai_message_dto))

                if not accumulated_final_ai_response: 
                 print(f"Warning: No AI response was accumulated for user {user_id} on use: {request.message}")
                 pass
                new_history_entries = [{"is_user": True, "message": request.message}]
                if accumulated_final_ai_response:
                    new_history_entries.append(
                        {"is_user": False, "message": accumulated_final_ai_response}
                    )
                await self._append_session_history_entries(
                    user_id=user_id,
                    session_id=request.session_id,
                    entries=new_history_entries,
                )
            
            except Exception as e:
                print(f"Error in stream_main_response_with_interactive_logic for user {user_id}: {str(e)}")
                # traceback.print_exc()
                yield "I apologize, but I'm having trouble processing your request right now."

    async def classify_user_input(self, user_input: str, language: str = "en") -> Dict[str, Any]:
        """
        Return dict like:
        { "type": "HABIT_UPDATE", "needs_follow_up": False }
        """
        try:
            result = await self.chat_divider_chain.ainvoke({"user_input": user_input, "language": language})
            if isinstance(result, dict):
                return result
            return json.loads(result) 
        except Exception as e:
            print(f"Classifier error: {e}")
            return {"type": "AMBIGUOUS_INPUT", "needs_follow_up": False}
        
    async def classify_settings_or_memory(self, user_input: str, language: str = "en") -> Dict[str, Any]:
        try:
            result = await self.settings_or_memory_router_chain.ainvoke({"user_input": user_input, "language": language})
            return result if isinstance(result, dict) else json.loads(result)
        except Exception as e:
            print(f"Settings/Mem router error: {e}")
            return {"route": "IGNORE", "confidence": 0.0}
        
    async def process_input_for_ai_settings(
        self,
        user_id: str,
        user_input: str,
        language: str = "en",
    ) -> AISettingsResponse:
        """
        Parses AI settings from the user's input and updates persistence via settings service.
        """
        try:
            parsed = await self.ai_settings_chain.ainvoke({"user_input": user_input, "language": language})
            if isinstance(parsed, str):
                try:
                    parsed = json.loads(parsed)
                except json.JSONDecodeError:
                    parsed = {}

            updated_settings = await self.setting_service.update_ai_settings(user_id, parsed)

            return updated_settings
        except Exception as e:
            print(f"Error in process_input_for_ai_settings for user {user_id}: {e}")
            return AISettingsResponse(updated_value={})
        
    async def process_user_settings_or_memory(
        self,
        user_id: str,
        user_input: str,
        local_timestamp_str: Optional[str] = None,
        language: str = "en",
    ) -> SettingsOrMemoryResponse:
        """
        Routes user input: if it's AI settings, update them; otherwise, run long-term memory pipeline.
        """
        try:
            route_obj = await self.classify_settings_or_memory(user_input, language=language)
            route = (route_obj or {}).get("route", "IGNORE")

            if route == "AI_SETTINGS":
                updated_settings = await self.process_input_for_ai_settings(user_id=user_id, user_input=user_input, language=language)
                return {
                    "path": "ai_settings",
                    "updated_value": updated_settings,
                }

            if route == "MEMORY":
                memory_res = await self.process_input_for_long_term_memory(
                    user_id=user_id,
                    user_input=user_input,
                    local_timestamp_str=local_timestamp_str,
                )
                
                return {
                    "path": "long_term_memory",
                    "updated_value": memory_res,
                }

            return IgnoredResponse()

        except Exception as e:
            print(f"Error in process_user_settings_or_memory for user {user_id}: {e}")
            return ErrorResponse()

    # ------------------------------------------------------------
    # Tracking Questions
    # ------------------------------------------------------------
    async def generate_and_store_tracking_questions(
        self,
        user_id: str,
        language: str = "ko",
        max_questions: str = "5",
        options_per_question: str = "3",
        goal_focus: str = "general",
        session_id: str | None = None,
        question_tag: str | None = None,      
        related_text: str | None = None,       
    ) -> list[dict]:
        try:
            health_metrics = await self.chat_service.get_memorized_data(user_id) or {}
            body_state_row = await self.body_simulator_service.get_user_body_state(user_id) or {}
            body_state = (body_state_row or {}).get("body_state") or body_state_row.get("state") or {}
            effective_tag = None
            if question_tag and question_tag.strip():
                effective_tag = question_tag.strip()
            elif goal_focus and goal_focus.strip() and goal_focus.strip().lower() != "general":
                effective_tag = goal_focus.strip()
            else:
                try:
                    effective_tag = await self.llm_generate_question_tag((related_text or "").strip(), language=language)
                except Exception as _:
                    effective_tag = None

            print(f"QUESTION GENERATOR: DEBUG: Effective tag: {effective_tag}")

            payload = {
                "body_state_json": json.dumps(body_state, ensure_ascii=False),
                "health_metrics_json": json.dumps(health_metrics, ensure_ascii=False),
                "local_timestamp": health_metrics.get("updated_at") or "",
                "language": language,
                "max_questions": max_questions,
                "options_per_question": options_per_question,
                "question_tag": (effective_tag or "general"),
                "related_text": (related_text or ""),
            }
            raw = await self.tracking_questions_chain.ainvoke(payload)
            try:
                parsed = json.loads(raw)
            except Exception as e:
                return []

            qs = parsed.get("questions", [])
            if not qs:
                return []

            batch = TrackingQuestionBatch(**parsed)
            if not self.question_catalog_service:
                return parsed.get("questions", [])

            inserted = await self.question_catalog_service.bulk_create_from_llm(batch)
            generated_ts = payload["local_timestamp"] or datetime.datetime.now(datetime.timezone.utc).isoformat()
            try:
                if self.user_question_binding_service and inserted:
                    await self.user_question_binding_service.bind_pending_for_user(
                        user_id=user_id,
                        questions=inserted,
                        generated_for_body_state_at=generated_ts,
                        session_id=session_id,
                    )
            except Exception as e:
                print("[tracking] bind pending error", str(e))
            return inserted
        except Exception as e:
            print("[tracking] fatal error", str(e))
            return []
    
    async def record_tracking_selection_and_reflect(
        self,
        user_id: str,
        question_id: str,
        question_tag: str,
        option_id: str,
        selection_key: str,
        client_local_timestamp_iso: str | None,
        session_id: str | None,
        redis_cli,
    ) -> dict | None:
        # fetch canonical question to copy data_capture and option text
        qrow = await self.question_catalog_service.get_by_id(question_id) if self.question_catalog_service else None
        opt = None
        if qrow and qrow.get("options"):
            for o in qrow["options"]:
                if o.get("id") == option_id or o.get("selection_key") == selection_key:
                    opt = o
                    break
        data_capture = opt.get("data_capture") if opt else None

        if self.user_question_binding_service:
            await self.user_question_binding_service.record_selection(
                user_id=user_id,
                question_id=question_id,
                session_id=session_id,
                option_id=option_id,
                selection_key=selection_key,
                data_capture=data_capture,
                client_local_timestamp_iso=client_local_timestamp_iso,
            )

        # reflect to body-state (reuse LIVE_EVENT path)
        event_text = f"user_selected:{selection_key}"
        request = ChatMessage(
            session_id=session_id or "tracking",
            message=event_text,
            is_user=True,
            client_local_timestamp_iso=client_local_timestamp_iso or "",
            chat_offset=0,
        )
        return await self.generate_body_simulator_update(
            user_id=user_id,
            request=request,
            redis_cli=redis_cli,
            classification={"type": "LIVE_EVENT"},
            # language not critical here since output is JSON-only; omit for default
        )

    async def _infer_question_tag_from_db(
        self,
        text: str,
        language: str = "ko",
    ) -> str | None:
        if not text or not self.question_catalog_service:
            return None
        t = text.lower()
        try:
            tags = await self.question_catalog_service.list_recent_tags(language=language, limit=200)
        except Exception as e:
            print(f"[questions] list_recent_tags error: {e}")
            return None
        if not tags:
            return None

        tokens = [w for w in t.replace("\n", " ").split() if w]
        token_set = set(tokens)

        for tag in tags:
            lt = tag.lower()
            if lt in token_set:
                return tag

        contained = [tag for tag in tags if tag and tag.lower() in t]
        if contained:
            return max(contained, key=lambda s: len(s))

        best_tag = None
        best_score = 0.0
        for tag in tags:
            lt = tag.lower()
            lt_tokens = set(lt.split())
            inter = len(lt_tokens & token_set)
            denom = max(1, len(lt_tokens))
            score = inter / denom
            if score > best_score:
                best_score = score
                best_tag = tag
        return best_tag if best_score >= 0.34 else None

    async def llm_generate_question_tag(self, user_input: str, language: str = "en") -> str | None:
        try:
            res = await self.question_tagifier_chain.ainvoke({"user_input": user_input, "language": language})
            if isinstance(res, dict):
                tag = (res or {}).get("question_tag")
                if isinstance(tag, str) and tag.strip():
                    return tag.strip()
        except Exception as e:
            print(f"[questions] tagifier error: {e}")
        return None

    async def get_or_generate_tracking_by_tag(
        self,
        user_id: str,
        question_tag: str,
        *,
        language: str = "ko",
        max_questions: str = "2",
        options_per_question: str = "3",
        goal_focus: str = "general",
        session_id: str | None = None,
        related_text: str | None = None,   
        prefer_existing: bool = True,    
    ) -> list[dict]:
        try:
            limit = int(max_questions) if isinstance(max_questions, str) else max_questions
        except Exception:
            limit = 2

        existing = []
        if prefer_existing and self.question_catalog_service:
            existing = await self.question_catalog_service.list_by_tag(
                question_tag=question_tag, language=language, limit=limit
            ) or []

        if existing:
            if self.user_question_binding_service:
                await self.user_question_binding_service.bind_pending_for_user(
                    user_id=user_id,
                    questions=existing,
                    session_id=session_id,
                )
            return existing[:limit]

        return await self.generate_and_store_tracking_questions(
            user_id=user_id,
            language=language,
            max_questions=str(limit),
            options_per_question=options_per_question,
            goal_focus=question_tag or goal_focus,  
            session_id=session_id,
            question_tag=question_tag,             
            related_text=(related_text or ""),     
              
        )
    # ------------------------------------------------------------