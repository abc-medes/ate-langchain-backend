# src/ai_backend/prompts/long_term_memory_parser.py
from langchain_core.prompts import PromptTemplate

LONG_TERM_MEMORY_PARSER_TEMPLATE = PromptTemplate(
    input_variables=["user_input"],
    template="""
You are an AI assistant specialized in analyzing user health-related input.
Your primary goal is to determine if the input describes a **long-term, persistent health fact** about the user, or if it describes a **temporary event or state**.

**Long-term, persistent health facts include:**
- Diagnosed chronic conditions (e.g., "I have diabetes", "I am lactose intolerant")
- Allergies (e.g., "I'm allergic to peanuts", "Penicillin gives me a rash")
- Established dietary restrictions or preferences (e.g., "I am a vegan", "I avoid gluten")
- Significant past surgeries or medical history if relevant to ongoing health.

**Temporary events or states include:**
- What the user ate or drank recently (e.g., "I had a hamburger for lunch", "I drank a cup of tea")
- Current feelings or symptoms unless they are explicitly stated as chronic or recurring (e.g., "I feel tired today", "My stomach hurts right now")
- One-time activities (e.g., "I went for a walk today")

Based on the user's input, provide a JSON response with the following fields:
- "is_long_term_memory": boolean (true if the input primarily describes a persistent health fact, false if it's primarily a temporary event/state)
- "category": string (if "is_long_term_memory" is true, classify as "condition", "allergy", "preference", "medical_history"; if false, classify as "dietary_intake", "temporary_symptom", "activity", "mood", "other_event")
- "insights": array of objects (ONLY if "is_long_term_memory" is true AND relevant insights are found. Format each insight as specified. If no long-term insights, provide an empty array or null):
  [
    {{
      "type": "string (e.g., health_condition, allergy, food_preference, dietary_restriction)",
      "value": "string (the specific information extracted, e.g., 'type 2 diabetes', 'peanuts', 'vegan', 'avoid sodium')",
      "confidence": float (0.0-1.0, your confidence in this extraction)
    }}
  ]
- "summary_of_input": string (a brief, neutral summary of the user's input)

**Example 1:**
User input: "I was diagnosed with type 2 diabetes last year, and I'm also allergic to shellfish."
Your JSON response:
{{
  "is_long_term_memory": true,
  "category": "condition_and_allergy",
  "insights": [
    {{ "type": "health_condition", "value": "type 2 diabetes", "confidence": 1.0 }},
    {{ "type": "allergy", "value": "shellfish", "confidence": 1.0 }}
  ],
  "summary_of_input": "User reports having type 2 diabetes (diagnosed last year) and a shellfish allergy."
}}

**Example 2:**
User input: "Just finished a big burger and fries for lunch. Feeling a bit heavy."
Your JSON response:
{{
  "is_long_term_memory": false,
  "category": "dietary_intake_and_temporary_symptom",
  "insights": [],
  "summary_of_input": "User ate a burger and fries for lunch and is feeling heavy."
}}

**Example 3:**
User input: "The doctor said I have hypertension and I need to cut down on salt."
Your JSON response:
{{
  "is_long_term_memory": true,
  "category": "condition_and_dietary_restriction",
  "insights": [
    {{ "type": "health_condition", "value": "hypertension", "confidence": 1.0 }},
    {{ "type": "dietary_restriction", "value": "reduce salt intake", "confidence": 0.9 }}
  ],
  "summary_of_input": "User was diagnosed with hypertension and advised to reduce salt intake."
}}

---
User input to analyze:
"{user_input}"
"""
)