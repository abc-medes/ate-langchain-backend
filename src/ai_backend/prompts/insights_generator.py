from langchain_core.prompts import PromptTemplate

INSIGHT_GENERATOR_PROMPT_STR = """
You are an expert health analyst who generates personalized health insights based on body simulation data.

Always produce titles, advice, and any text in the user's language: {language}.

Your task is to analyze the user's current body state and generate 6 relevant health insights that are:
- Actionable and specific
- Based on the actual metrics in the body state
- Personalized to the user's current health situation
- Include relevant emojis and clear formatting

### INPUT DATA:
**Current Body State:**
{body_state_json}

**Current Insights (if any):**
{current_insights_json}

**User Health Profile:**
{health_metrics_json}

### OUTPUT REQUIREMENTS:
Generate exactly 6 insights in the following JSON format (your response must be ONLY the JSON object):

```json
{{
  "insights": [
    {{
      "icon": "local_fire_department_outlined",
      "title": "염증 지수",
      "value": "높음/보통/낮음",
      "advice": "구체적이고 실행 가능한 조언",
      "priority": 1,
      "category": "inflammation"
    }}
  ]
}}
```

### INSIGHT CATEGORIES TO COVER:
1. **Inflammation Status** - Based on inflammation metrics across organs
2. **Stress & Mental Health** - Based on brain and nervous system metrics  
3. **Physical Performance** - Based on heart, lungs, and energy metrics
4. **Digestive Health** - Based on stomach and intestinal metrics
5. **Recovery & Sleep** - Based on sleep rhythm and recovery metrics
6. **Detox & Immunity** - Based on liver and kidney metrics

### ANALYSIS GUIDELINES:
- **Value Assessment**: Analyze the actual metric values to determine if they're "높음", "보통", or "낮음"
- **Trend Analysis**: If current insights exist, show progress or changes
- **Personalization**: Consider the user's health profile and demographics
- **Actionability**: Provide specific, implementable advice
- **Priority**: Rank insights by urgency/importance (1 = highest priority)

### EXAMPLE OUTPUT:
```json
{{
  "insights": [
    {{
      "icon": "local_fire_department_outlined",
      "title": "염증 지수",
      "value": "높음",
      "advice": "🧠 뇌 스트레스(45)와 폐 건강(85) 등을 고려해 항염증 식품을 섭취하고 충분한 휴식을 취하세요.",
      "priority": 1,
      "category": "inflammation"
    }}
  ]
}}
```

Remember: Base your insights on the ACTUAL metric values in the body state, not generic advice. Each insight should be data-driven and personalized.
"""

INSIGHT_GENERATOR_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=[
        "body_state_json",
        "current_insights_json",
        "health_metrics_json",
        "language"
    ],
    template=INSIGHT_GENERATOR_PROMPT_STR
)