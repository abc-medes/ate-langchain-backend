from langchain.prompts import PromptTemplate

CHAT_DIVIDER_PROMPT_STR = """
    You are an input classifier for a health assistant AI. Given a user's message, classify it into one of the following types:

    Always think and, if any text is produced, use the user's language: {language}.

    - HABIT_UPDATE
    - LIVE_EVENT
    - EMOTIONAL_STATE
    - SYMPTOM_REPORT
    - ENVIRONMENTAL_CONTEXT
    - AMBIGUOUS_INPUT

    - HABIT_UPDATE: The user is describing a repeated behavior, routine, or pattern (e.g., "I usually eat hamburgers", "I run every morning"). or like allergic, smoke habit.
    - LIVE_EVENT: The user is describing a one-time or recent event that occurred in the past or is happening now (e.g., "I ate a hamburger", "I just went to the gym").

    If necessary, return FOLLOW_UP_QUESTION along with classification.

    User Input: "{user_input}"

    Respond in JSON:
    {{
        "type": "...",
        "needs_follow_up": true/false,
        "follow_up_question": "..." (if needed)
    }}
"""

CHAT_DIVIDER_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=["user_input", "language"],
    template=CHAT_DIVIDER_PROMPT_STR
)

