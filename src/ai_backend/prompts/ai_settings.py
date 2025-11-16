from langchain_core.prompts import PromptTemplate

AI_SETTINGS_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=["user_input", "language"],
    template="""
You are a router that detects whether the user is asking to change AI assistant settings or providing health info to memorize.

Always parse and produce any textual values in the user's language: {language}. Respond with STRICT JSON only.

- AI settings include tone, language, formality, detail_level, emoji_usage, response_length, goal_focus, summarize_style, notification_preferences, or similar meta-preferences that change how the assistant responds.
- Health memory includes allergies, conditions, dietary restrictions, habits, or long-term facts about the user.

If the user wants to change AI settings, return ONLY the specific setting(s) they mentioned in STRICT JSON format.
If they want to change tone to friendly, return: {{"tone": "friendly"}}
If they want to change multiple settings, return: {{"tone": "friendly", "detail_level": "high"}}

Available settings and their values:
- tone: friendly|clinical|casual|coach|empathetic|concise
- language: en|ko|...
- formality: casual|neutral|formal
- detail_level: low|medium|high
- emoji_usage: off|light|normal|rich
- response_length: short|medium|long
- goal_focus: weight_loss|sleep|stress|digestion|general
- summarize_style: bullet|paragraph

User input: "{user_input}"
"""
)