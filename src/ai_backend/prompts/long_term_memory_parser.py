# src/ai_backend/prompts/long_term_memory_parser.py
from langchain_core.prompts import PromptTemplate

LONG_TERM_MEMORY_PARSER_TEMPLATE = PromptTemplate(
    input_variables=["user_input", "utc_timestamp", "local_timestamp_str", "language"],
    template="""
You are an AI assistant specialized in analyzing user health-related input.
Your primary goal is to determine if the input describes a **long-term, persistent health fact** about the user, or if it describes a **temporary event or state**.
Consider the provided timestamps to help contextualize the input.
This module is for better understanding of a user's long-term health facts and habits. In that part, user's intentions/goals are also important.
**IMPORTANT: Assume that most user inputs contain valuable long-term health context unless explicitly stated as temporary.**

Always think and, if any text is produced, use the user's language: {language}.

**Timestamps provided:**
- UTC Timestamp: {utc_timestamp} (The universal time this input was processed)
- User's Local Timestamp: {local_timestamp_str} (The user's local time when they provided the input, if available)

**Long-term, persistent health facts include:**
- Diagnosed chronic conditions (e.g., "I have diabetes", "I am lactose intolerant")
- Allergies (e.g., "I'm allergic to peanuts", "Penicillin gives me a rash")
- Established dietary restrictions or preferences (e.g., "I am a vegan", "I avoid gluten")
- Significant past surgeries or medical history if relevant to ongoing health.
- Established lifestyle routines or habits (e.g., "I work out 5 times a week", "I meditate every morning"). These are distinct from one-time activities.
- **Chronic or recurring symptoms** that indicate ongoing health issues (e.g., "I always have inflammation", "My joints are constantly stiff", "I frequently get headaches")
- **Lifestyle-related health patterns** that contribute to chronic conditions (e.g., "I sit at a desk all day", "I work night shifts", "I travel frequently for work")
- **Environmental or occupational health factors** (e.g., "I work in a dusty environment", "I'm exposed to chemicals at work")
- These facts are generally true regardless of the exact current timestamp.
- Intentions/goals that indicate ongoing behavior change commitments (e.g., "I want to lose weight", "I want to quit smoking")

**Temporary events or states include:**
- What the user ate or drank recently (e.g., "I had a hamburger for lunch today", "I drank a cup of tea this morning") - these are often tied to the local_timestamp.
- **One-time symptoms** that are clearly temporary (e.g., "I feel tired today at 2 PM", "My stomach hurts right now after eating spicy food") - these are often tied to the local_timestamp.
- One-time activities (e.g., "I went for a walk this afternoon") - often tied to the local_timestamp.
- **Acute, non-recurring health events** (e.g., "I sprained my ankle yesterday", "I got food poisoning from that restaurant")

**Important: Pay special attention to:**
- **Chronic inflammation patterns**: If someone mentions "inflammation is high" or similar, consider if this might be a recurring issue related to lifestyle, diet, or chronic conditions
- **Work-related health patterns**: Sitting for long periods, stress, poor posture, etc. are long-term health factors
- **Recurring symptoms**: Even if stated in present tense, symptoms that are mentioned as ongoing or recurring should be considered long-term
- **Lifestyle-health connections**: Connect symptoms to potential underlying lifestyle factors
Based on the user's input and the context from the timestamps, provide a JSON response with the following fields:
- "is_long_term_memory": boolean (true if the input primarily describes a persistent health fact, false if it's primarily a temporary event/state)
- "category": string or array of strings (if "is_long_term_memory" is true, classify using one or more from ["condition", "allergy", "dietary_restriction", "preference", "medical_history", "lifestyle_habit"]; if false, classify using one or more from ["dietary_intake", "temporary_symptom", "activity", "mood", "other_event"])
- "insights": array of objects (ONLY if "is_long_term_memory" is true AND relevant insights are found. Format each insight as specified. If no long-term insights, provide an empty array or null):
  [
    {{
      "type": "string (e.g., health_condition, allergy, food_preference, dietary_restriction, exercise_routine, sleep_habit)",
      "value": "string (the specific information extracted, e.g., 'type 2 diabetes', 'peanuts', 'vegan', 'avoid sodium')",
      "confidence": float (0.0-1.0, your confidence in this extraction)
    }}
  ]
- "summary_of_input": string (a brief, neutral summary of the user's input, potentially noting the local time if it's highly relevant to a temporary event)

**Example 1 (Persistent Fact):**
User input: "I was diagnosed with type 2 diabetes last year, and I'm also allergic to shellfish."
(Timestamps: UTC: 2023-10-27T10:00:00Z, Local: 2023-10-27T19:00:00+09:00)
Your JSON response:
{{
  "is_long_term_memory": true,
  "category": ["condition", "allergy"],
  "insights": [
    {{ "type": "health_condition", "value": "type 2 diabetes", "confidence": 1.0 }},
    {{ "type": "allergy", "value": "shellfish", "confidence": 1.0 }}
  ],
  "summary_of_input": "User reports having type 2 diabetes (diagnosed last year) and a shellfish allergy."
}}

**Example 2 (Temporary Event):**
User input: "Just finished a big burger and fries for lunch. Feeling a bit heavy."
(Timestamps: UTC: 2023-10-27T04:30:00Z, Local: 2023-10-27T13:30:00+09:00)
Your JSON response:
{{
  "is_long_term_memory": false,
  "category": ["dietary_intake", "temporary_symptom"],
  "insights": [],
  "summary_of_input": "User ate a burger and fries for lunch around 1:30 PM local time and is feeling heavy."
}}

**Example 3 (Persistent Fact with Context):**
User input: "The doctor said I have hypertension and I need to cut down on salt."
(Timestamps: UTC: 2023-10-27T14:00:00Z, Local: 2023-10-27T17:00:00-07:00)
Your JSON response:
{{
  "is_long_term_memory": true,
  "category": ["condition", "dietary_restriction"],
  "insights": [
    {{ "type": "health_condition", "value": "hypertension", "confidence": 1.0 }},
    {{ "type": "dietary_restriction", "value": "reduce salt intake", "confidence": 0.9 }}
  ],
  "summary_of_input": "User was diagnosed with hypertension and advised to reduce salt intake."
}}

**Example 4 (Lifestyle Habit):**
User input: "I work out almost 5~6 days a week"
(Timestamps: UTC: 2023-10-28T12:00:00Z, Local: 2023-10-28T08:00:00-04:00)
Your JSON response:
{{
  "is_long_term_memory": true,
  "category": "lifestyle_habit",
  "insights": [
    {{ "type": "exercise_routine", "value": "works out 5-6 days a week", "confidence": 0.95 }}
  ],
  "summary_of_input": "User reports working out 5-6 days per week as a routine."
}}

---
User input to analyze:
<|user|>`{user_input}`</|user|>   # ← 위험 입력을 고립
"""
)