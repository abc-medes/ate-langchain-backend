import logging
import operator
import traceback
from typing import Annotated, List, Sequence, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import Runnable, RunnableConfig
from langgraph.graph import END, StateGraph

logger = logging.getLogger(__name__)

class ConversationGraphState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], operator.add]
    user_input: str
    system_overview: str
    conversation_summary: str
    persistent_health_data: str
    current_ai_response: str
    local_timestamp: str
    event_time_offset: int
    classification_type: str
    classification_guide: str
    language: str

def prepare_and_add_user_message_node(state: ConversationGraphState) -> ConversationGraphState:
    """
    Adds the current user_input from the state as a HumanMessage 
    to be appended to the messages list.
    """
    updated_messages: List[BaseMessage] = list(state.get("messages", []))
    updated_messages.append(HumanMessage(content=state.get("user_input", "")))
    return {
        **state,
        "messages": updated_messages,
    }

async def call_llm_node(state: ConversationGraphState, config: RunnableConfig, main_chat_llm_chain: Runnable) -> ConversationGraphState:
    """
    Calls the main LLM chain with the current conversation state (including history)
    and streams the AI's response. Appends the AI's response as an AIMessage.
    Requires 'main_chat_llm_chain' to be passed, typically via config or partial function.
    """
    
    chain_input = {
        "chat_history": state.get("messages", []),
        "system_overview": state.get("system_overview", ""),
        "conversation_summary": state.get("conversation_summary", ""),
        "persistent_health_data": state.get("persistent_health_data", ""),
        "user_input": state.get("user_input", ""),
        "local_timestamp": state.get("local_timestamp", ""),
        "event_time_offset": state.get("event_time_offset", 0),
        "classification_type": state.get("classification_type", "AMBIGUOUS_INPUT"),
        "classification_guide": state.get("classification_guide", ""),
        "language": state.get("language", "en"),
    }
    
    ai_response_content = ""
    try:
        async for chunk in main_chat_llm_chain.astream(chain_input, config=config):
            ai_response_content += chunk
        
        return {
            "messages": [AIMessage(content=ai_response_content)],
            "current_ai_response": ai_response_content
        }
    except Exception as e:
        logger.error(f"Error in call_llm_node: {e}")
        traceback.print_exc()
        return {
            "messages": [AIMessage(content="Sorry, I encountered an issue processing that.")],
            "current_ai_response": "Sorry, I encountered an issue processing that."
        }

def create_conversational_graph(main_chat_llm_chain_for_node: Runnable) -> StateGraph:
    """
    Creates and compiles the conversational state graph.
    The main_chat_llm_chain needs to be passed to be used by the call_llm_node.
    """
    workflow = StateGraph(ConversationGraphState)

    workflow.add_node("prepare_and_add_user_message", prepare_and_add_user_message_node)
    
    # Bind the main_chat_llm_chain to the call_llm_node
    # One way is to use .with_config or pass it via the config dynamically,
    # or use a partial function if the chain is fixed at graph creation time.
    # For simplicity, we'll have call_llm_node expect it as an argument,
    # and LLMService will use functools.partial to bind it.
    # An alternative is to make the LLMService instance itself or its chain accessible globally or via context,
    # but partial is cleaner for this separation.
    
    # We need to make sure the 'main_chat_llm_chain' argument is correctly passed to call_llm_node.
    # LangGraph allows node functions to receive the config, which can be used to pass runnables.
    # A simpler way for this structure is if LLMService constructs the node with the chain.
    # Let's adjust `call_llm_node` to accept `main_chat_llm_chain` directly, and we'll bind it in LLMService.

    # The node definition in add_node needs to match the signature.
    # If call_llm_node takes (state, config, main_chat_llm_chain),
    # we can't directly add it.
    # Instead, LLMService will create a partial function for the node.
    
    workflow.add_node("call_llm", call_llm_node) # This will be a partial function in LLMService

    workflow.set_entry_point("prepare_and_add_user_message")
    workflow.add_edge("prepare_and_add_user_message", "call_llm")
    workflow.add_edge("call_llm", END)

    return workflow.compile() 