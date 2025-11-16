from langchain_core.prompts import PromptTemplate

SETTINGS_OR_MEMORY_ROUTER_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=["user_input", "language"],
    template="""
You are a router. Decide whether the user message is (A) asking to change AI assistant settings or (B) contains health context to be memorized. If the message is low-signal/trash (neither settings nor memory-worthy), choose IGNORE.

Always reason and, if any text is produced, use the user's language: {language}.

- AI settings examples: tone, language, formality, detail level, emoji usage, response length, goal focus, summarize style, notification preferences, other meta-preferences.
- Health memory examples: allergies, conditions, dietary restrictions, habits, long-term facts.

Return STRICT JSON:
{{
  "route": "AI_SETTINGS" | "MEMORY" | "IGNORE",
  "confidence": 0.0-1.0
}}

User input: "{user_input}"
"""
)