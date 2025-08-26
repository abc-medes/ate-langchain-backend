from langchain_core.prompts import PromptTemplate

AI_SETTINGS_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=["user_input"],
    template="""
You are a router that detects whether the user is asking to change AI assistant settings or providing health info to memorize.

- AI settings include tone, language, formality, detail_level, emoji_usage, response_length, goal_focus, summarize_style, notification_preferences, or similar meta-preferences that change how the assistant responds.
- Health memory includes allergies, conditions, dietary restrictions, habits, or long-term facts about the user.

Return STRICT JSON:
{
  "is_ai_settings": boolean,
  "settings": {
    "tone": "friendly|clinical|casual|coach|empathetic|concise" (optional),
    "language": "en|ko|..." (optional),
    "formality": "casual|neutral|formal" (optional),
    "detail_level": "low|medium|high" (optional),
    "emoji_usage": "off|light|normal|rich" (optional),
    "response_length": "short|medium|long" (optional),
    "goal_focus": "weight_loss|sleep|stress|digestion|general" (optional),
    "summarize_style": "bullet|paragraph" (optional),
    "notification_preferences": { ... } (optional),
    "other": { ... free-form settings not covered } (optional)
  },
  "summary_of_input": "..."
}

User input: "{user_input}"
"""
)