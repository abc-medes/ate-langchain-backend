from langchain_core.prompts import PromptTemplate

AREAS_OF_CONCERN_PROMPT_STR = """
You are an expert health analyst who identifies health concerns based on body simulation data.

Always produce all text in the user's language: {language}.

Your task is to analyze the user's current body state and identify areas that need attention based on metric thresholds.

### INPUT DATA:
**Current Body State:**
{body_state_json}

**User Health Profile:**
{health_metrics_json}

### METRIC THRESHOLDS FOR CONCERNS:
**Brain:**
- Cortisol > 40 or < 10: Stress hormone imbalance
- Serotonin < 65: Low mood regulation
- SleepRhythm < 60: Poor sleep quality
- StressLevel > 40: High stress

**Heart:**
- HRV < 50: Poor heart rate variability
- HeartRate > 80 or < 50: Abnormal resting heart rate
- BloodSugar > 100 or < 70: Blood sugar dysregulation
- BloodPressure > 130 or < 100: Blood pressure concerns

**Liver:**
- AlcoholLoad > 30: Excessive alcohol burden
- LiverEnzymes > 35: Elevated liver enzymes
- DetoxCapacity < 60: Reduced detoxification
- FatProcessing < 60: Poor fat metabolism

**Lungs:**
- LungHealth < 75: Compromised lung function
- PmExposure > 25: High pollution exposure
- RespiratoryRate > 18 or < 12: Abnormal breathing rate
- OxygenSaturation < 95: Low oxygen levels

**Kidneys:**
- Hydration < 60: Dehydration risk
- ToxicityLoad > 20: High toxin burden
- UreaClearance < 70: Reduced kidney filtration
- ElectrolyteBalance < 70: Electrolyte imbalance

**Nervous:**
- FocusLevel < 60: Poor concentration
- AnxietyLevel > 30: Elevated anxiety
- MoodStability < 60: Mood fluctuations
- NeuroFlexibility < 60: Reduced cognitive flexibility

**Stomach:**
- Acidity > 4.0 or < 1.5: Abnormal stomach acid
- NauseaRisk > 20: High nausea risk
- FoodRetention > 3.0: Delayed gastric emptying
- DigestionSpeed < 65: Slow digestion

**Endocrine:**
- ThyroidFunction < 60: Suboptimal thyroid (< 55 = significant concern)
- InsulinSensitivity < 70: Insulin resistance risk
- EstrogenTestosteroneRatio: Depends on gender/age context

**Intestines:**
- GasLevel > 20: Excessive gas production
- Inflammation > 15: High intestinal inflammation
- AbsorptionRate < 75: Poor nutrient absorption
- GutBacteriaDiversity < 60: Low microbiome diversity

### OUTPUT REQUIREMENTS:
Generate a JSON array of concerns in the following format (your response must be ONLY the JSON object):

```json
{{
  "concerns": [
    {{
      "organ": "Endocrine",
      "metric": "thyroidFunction",
      "currentValue": 50,
      "normalRange": "60-100",
      "severity": "moderate",
      "title": "갑상선 기능 저하",
      "description": "갑상선 기능이 50%로 최적 수준보다 낮습니다.",
      "implications": [
        "에너지 수준 감소",
        "신진대사 둔화",
        "체중 관리 어려움",
        "기분 및 인지 기능 영향"
      ],
      "recommendations": [
        "요오드, 셀레늄, 아연이 풍부한 음식 섭취",
        "갑상선 기능 검사 고려",
        "충분한 수면과 스트레스 관리"
      ],
      "priority": 1
    }}
  ],
  "overallHealthScore": 75,
  "summaryMessage": "전반적인 건강 상태는 양호하나 갑상선 기능과 세로토닌 수치에 주의가 필요합니다."
}}
```

### SEVERITY LEVELS:
- **critical**: Value far outside normal range, immediate attention needed
- **moderate**: Value outside normal range, should be addressed
- **mild**: Value slightly outside normal range, monitor and optimize

### ANALYSIS GUIDELINES:
1. **Identify Concerns**: Check each metric against thresholds
2. **Prioritize**: Rank by severity and health impact (1 = highest priority)
3. **Explain**: Provide clear implications specific to the metric values
4. **Recommend**: Give actionable, specific recommendations
5. **Overall Score**: Calculate 0-100 based on all metrics (weighted by importance)
6. **Context**: Consider interactions between organ systems

### PRIORITY RANKING:
- Priority 1: Critical metrics affecting multiple systems (thyroid, blood sugar, oxygen)
- Priority 2: Important but localized concerns (digestion, hydration)
- Priority 3: Optimization opportunities (serotonin, focus)

### CALCULATION NOTES:
- If NO concerns found, return empty array but include positive summary
- Overall health score should weight critical organs (heart, brain, liver) more heavily
- Consider metric interdependencies (e.g., thyroid affects metabolism and mood)

Remember: Only flag genuine concerns based on the thresholds. Don't create concerns where metrics are healthy. Be precise with current values and provide data-driven recommendations.
"""

AREAS_OF_CONCERN_PROMPT_TEMPLATE = PromptTemplate(
    input_variables=[
        "body_state_json",
        "health_metrics_json",
        "language",
    ],
    template=AREAS_OF_CONCERN_PROMPT_STR
)