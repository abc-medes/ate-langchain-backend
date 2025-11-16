from langchain_core.prompts import PromptTemplate

QUESTION_TAGIFIER_PROMPT_STR = """
You extract a concise topic tag for interactive tracking questions.

Think in the user's language: {language}. Output remains ASCII snake_case.

Rules:
- Output a single tag that best represents the user’s most relevant, actionable topic.
- Format: lowercase, snake_case, 3-5 words. ASCII letters, numbers, underscore only.
- Open-topic: any human behavior/health context allowed (e.g., sexual_behavior, alcohol_intake, hydration, stress, digestion, allergy, medication, symptom, mood, energy, pain, period, libido, sleep, workout, weight, body_fat, etc.).
- Prefer specific over generic (e.g., "menstrual_cramps" over "pain") when clear.
- No PII, no names, no dates, no raw numbers (e.g., avoid “weight_72kg”).
- If multiple candidates, choose the one most aligned with the user’s latest intent.
- Return JSON only: {{ "question_tag": "<tag>" }}

INPUT:
- user_input: {user_input}
"""

QUESTION_TAGIFIER_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=["user_input", "language"],
    template=QUESTION_TAGIFIER_PROMPT_STR,
)