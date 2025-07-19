from langchain.prompts import PromptTemplate

CHAT_DIVIDER_PROMPT_STR = """
    You are an input classifier for a health assistant AI. Given a user's message, classify it into one of the following types:

    - HABIT_UPDATE
    - LIVE_EVENT
    - EMOTIONAL_STATE
    - SYMPTOM_REPORT
    - ENVIRONMENTAL_CONTEXT
    - AMBIGUOUS_INPUT

    If necessary, return FOLLOW_UP_QUESTION along with classification.

    User Input: "{user_input}"

    Respond in JSON:
    {
    "type": "...",
    "needs_follow_up": true/false,
    "follow_up_question": "..." (if needed)
    }
"""

CHAT_DIVIDER_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=["user_input"],
    template=CHAT_DIVIDER_PROMPT_STR
)

