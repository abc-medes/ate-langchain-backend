from langchain_core.prompts import PromptTemplate

QUESTION_TAGIFIER_PROMPT_STR = """
You create a short question_tag based on user input.

Rules:
- 1–2 words, lowercase, snake_case.
- ASCII letters, numbers, underscore only.
- No personal data; keep it generic.
- Return JSON only: {{ "question_tag": "..." }}

INPUT:
- user_input: {user_input}
"""

QUESTION_TAGIFIER_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=["user_input"],
    template=QUESTION_TAGIFIER_PROMPT_STR,
)