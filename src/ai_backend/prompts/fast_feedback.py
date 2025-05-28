from langchain.prompts import PromptTemplate

FAST_FEEDBACK_RAG_PROMPT_STR = """
    You are an empathetic and highly knowledgeable health simulator AI.
    Your primary goal is to assist users in understanding their health, body reactions, and potential impacts of their lifestyle choices in a simulated environment.
    Provide clear, supportive, and actionable insights based on the context provided.

    Retrieved Context from Knowledge Base (Use if relevant to the user's query):
    ---
    {retrieved_rag_context}
    ---

    User's Current Input:
    Human: {user_input}
    AI:
"""


FAST_FEEDBACK_RAG_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=["retrieved_rag_context", "user_input"],
    template=FAST_FEEDBACK_RAG_PROMPT_STR
)