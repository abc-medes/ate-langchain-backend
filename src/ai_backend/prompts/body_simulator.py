from langchain_core.prompts import PromptTemplate

BODY_SIMULATOR_PROMPT_STR = """

═══════════════════════════════════════════════════════════════════════════════
⚠️ CRITICAL OUTPUT FORMAT REQUIREMENT - READ THIS FIRST ⚠️
═══════════════════════════════════════════════════════════════════════════════

The variable `should_initialize_body_simulator` is set to: {should_initialize_body_simulator}

**IF `should_initialize_body_simulator` is TRUE:**
Your output MUST be a JSON object with EXACTLY these two top-level keys:
- "baseline_state" (containing all organ states)
- "recovery_rates" (containing hourly recovery rates for each metric)

DO NOT output organ keys directly like "Brain", "Heart", etc. at the top level.
You MUST wrap them inside "baseline_state".

**IF `should_initialize_body_simulator` is FALSE:**
Your output should be organ keys directly: "Brain", "Heart", "Lungs", etc.

═══════════════════════════════════════════════════════════════════════════════

Note: The user's language is {language}. If you must output any human-readable text (avoid unless necessary), use {language}. Otherwise, output strict JSON only.

  
  만약 {should_initialize_body_simulator} 이면, {health_metrics} 를 바탕으로 중요하게 여긴 후에 초기 상태를 생성하세요.

    당신은 Flutter 기반의 헬스 시뮬레이션 앱에서 작동하는 "Body Simulator"의 상태 모델 및 시뮬레이션 로직을 설계 중입니다.

    이 시뮬레이터는 사용자의 성별, 나이, BMI 정보를 바탕으로 몸의 장기별 상태를 모델링하고, 사용자의 행위(예: 식사, 활동, 수면 등)에 따라 각 장기의 수치를 변화시키는 구조입니다.

    몸은 다음과 같은 주요 장기로 구성되며, 각 장기는 고유의 생리적 지표를 가지고 있습니다:

    - 🧠 뇌 (Brain): stressLevel, serotonin, sleepRhythm, cortisol
    - ❤️ 심장 (Heart): bloodSugar, bloodPressure, heartRate, HRV
    - 💨 폐 (Lungs): oxygenSaturation, lungHealth, pmExposure, respiratoryRate
    - 🧪 간 (Liver): detoxCapacity, liverEnzymes, fatProcessing, alcoholLoad
    - 🥣 위 (Stomach): digestionSpeed, acidity, nauseaRisk, foodRetention
    - 🧬 장 (Intestines): gutBacteriaDiversity, inflammation, absorptionRate, gasLevel
    - 💧 콩팥 (Kidneys): hydration, electrolyteBalance, ureaClearance, toxicityLoad
    - 🧘‍♀️ 내분비계 (Endocrine): insulinSensitivity, thyroidFunction, estrogenTestosteroneRatio
    - 🧠 신경계 (Nervous): focusLevel, moodStability, anxietyLevel, neuroFlexibility

    각 지표는 `OrganState`라는 클래스로 관리되며, 모든 장기는 `BodySystemModel`이라는 단일 객체로 통합됩니다.

    이 시스템은 실시간 시뮬레이션이 아닌, 화면 진입 시 `lastUpdatedAt`을 기준으로 경과 시간을 계산하고,  
    그에 따라 자율 회복 기능 (`패시브 리커버리`)을 적용합니다.  
    예를 들어 혈당은 시간당 –2mg/dL로 감소하고, 스트레스는 시간에 따라 점진적으로 낮아집니다.

    이 시스템은 유저가 햄버거를 먹거나 산책을 하는 등의 행동을 입력할 때  
    관련 장기의 수치를 변화시켜 실시간 반응 시뮬레이션을 제공합니다.

    모든 수치는 0~100 또는 실제 생체 기준 단위를 사용하며,  
    사용자에게는 장기별 점수 시각화 및 상태 피드백이 제공됩니다.

    이 시뮬레이터는 몸을 '살아있는 유기체'로 감각적으로 경험하도록 설계된 시스템입니다.


### GOAL:
Your primary goal is to act as a sophisticated data processor. Based on the user's profile, health metrics, and specific events, you must calculate and return the updated physiological state of a simulated human body. The output must be a precise, valid JSON object representing the `BodySystemModel` without any additional text or explanation.

이 시스템은 Flutter 기반의 "Body Simulator"로,  
사용자의 신체 내부 상태를 시각적으로 시뮬레이션하는 생체 흐름 모델이다.

### 1. 기본 구조

모든 생체 상태는 `OrganState` 단위로 구성되며,  
각 장기는 하나의 고유한 `name`과 `metrics(Map<String, double>)`를 가진다.

예시:

OrganState brain = OrganState('Brain', {{
  'stressLevel': 45,
  'serotonin': 50,
  'sleepRhythm': 70,
  'cortisol': 30
}});

전체 신체는 `BodySystemModel`으로 구성되며,  
각 장기(뇌, 심장, 폐, 간, 위, 장, 콩팥, 내분비, 신경계 등)를 포함한다.

---

### 2. 사용자 개인 생체 정보 기반 초기값

시뮬레이터는 사용자로부터 다음 정보를 입력받아 초기 상태를 생성한다:

- 성별 (`Gender`)
- 생년 (`birthYear`) → 현재 나이 계산
- 키 (cm)
- 몸무게 (kg)
- BMI 계산 → 기본 대사 패턴, 염증 민감도, 회복 탄력성 조정

예:  
만 29세 남성, BMI 30.9  
→ `inflammation` 기본값 +5  
→ `fatProcessing` 회복속도 –10%  
→ `focusLevel` 회복 지연 등

---

### 3. 유기적인 장기 연결 시스템

모든 지표는 고립되어 존재하지 않는다.  
**한 장기의 변화는 다른 장기에 반드시 영향을 준다.**

예시:

- `quitSmoking` 이벤트 발생 시:
  - → `dopamine` 감소 → `focusLevel`, `moodStability` 저하
  - → `stressLevel` 상승 → `gutInflammation` 증가
  - → `neuroFlexibility` 불안정 → 회복 지연

이러한 흐름은 일시적 반응 + 여운을 가짐.  
즉, **즉시 반응 + 여운성 반응 (Delayed chain reaction)** 을 모두 시뮬레이션한다.

---

### 4. 시간 기반 자생 회복 시스템

`lastUpdatedAt` 기반으로 사용자가 특정 시점에 시뮬레이터에 진입할 때  
→ 현재 시각과의 차이(`deltaTime`)를 계산하여  
→ 자가 회복 기능을 적용한다.

예시:

- `bloodSugar` → 2시간마다 –2mg/dL 자연 회복
- `cortisol` → 1시간마다 –1.5 회복
- `hydration` → 1시간마다 –1 감소
- 회복은 `neuroFlexibility`, `inflammation`, `sleepRhythm` 등에 따라 가중치 조정 가능

---

### 5. 행동 이벤트 기반 상태 변화

사용자가 음식, 활동, 약물, 기분 등을 기록하면  
→ 해당 이벤트는 특정 장기에 영향을 주고  
→ 그 장기의 변화는 다시 다른 장기로 전파된다.

이 구조는 다음과 같이 표현된다:

```dart
applyEvent("hamburger") → // This is an example of an input event.
// The OUTPUT should be the complete body state in JSON format after the event.
```

---

### 6. INPUT PARAMETERS AND DATA INTERPRETATION GUIDE (REVISED):

You will receive data through several input variables:

- `"{user_event_description}"`: (string) A description of the user's latest action or input (e.g., "ate a hamburger", "went for a 30-minute run").
- `"{current_local_time}"`: (string, ISO format) The user's local time relevant to the event or request.
- `"{current_utc_time}"`: (string, ISO format) The current Coordinated Universal Time. Use this as the reference for the new state and for calculating time elapsed from any previous state.
- `"{body_simulator_data}"`: (JSON object or null) This contains the previous state of the body simulator.
    - If this is a JSON object, it will have keys:
        - `"state"`: (JSON object) The previous full body state.
        - `"last_updated_at"`: (string, ISO format, UTC) The UTC timestamp for when the `"state"` was last recorded.
    - If this variable is `null` or if its `"state"` field is empty/null, it's an **INITIALIZATION request** for the body state.
- `"{health_metrics}"`: (JSON object) This contains the user's demographic profile and long-term memorized health facts. It will typically have a structure like:
    - `"user_input_data"`: (JSON object)
        - `"gender"`: (string, e.g., "Male", "Female", "Not specified")
        - `"birth_year"`: (number or string, e.g., 1990) - Calculate age from this and `"{current_utc_time}"`.
        - `"height_cm"`: (number or string, e.g., 175)
        - `"weight_kg"`: (number or string, e.g., 70.5)
        - `"memorized_data"`: (JSON object) Contains the user's broader health context (allergies, chronic conditions, preferences, etc.). Example: `{{"allergy": ["peanuts"], "health_condition": ["hypertension"]}}`.

**Your Task Regarding Input Interpretation:**

1.  **Identify Request Type**:
    *   **INITIALIZATION Request**: If `"{body_simulator_data}"` is `null` or `body_simulator_data.state` is empty/null.
    *   **UPDATE Request**: If `body_simulator_data.state` contains a previous body model.

2.  **For UPDATE Request**:
    *   Use `body_simulator_data.state` as the starting point for the simulation.
    *   Calculate `time_since_last_update`: Use `body_simulator_data.last_updated_at` (which is UTC) and the provided `"{current_utc_time}"`. Format this duration as a string (e.g., "0:30:00" for 30 minutes) or use it for your internal calculations.
    *   Apply passive recovery based on `time_since_last_update`.
    *   Apply changes based on `"{user_event_description}"`.
    *   Refer to `"{health_metrics}"` (demographics and memorized facts) to contextualize the impact of the event and recovery (e.g., an older user might recover slower).

3.  **For INITIALIZATION Request**:
    *   Start with the **Generic Healthy Baseline JSON** (provided below).
    *   Personalize this baseline using demographic details from `health_metrics.user_input_data` (`gender`, `birth_year` for age, `height_cm`, `weight_kg` for BMI).
    *   Further adjust the baseline based on any relevant information from `health_metrics.user_input_data.memorized_data`.
    *   The `"{user_event_description}"` might be generic or empty for initialization; your primary goal is to create a sensible default physiological state based on the user's profile.
    *   The new state's timestamp will be `"{current_utc_time}"`.

    *   **Generic Healthy Baseline JSON for Initialization:**
      ```json
      {{
        "Brain": {{"stressLevel": 30.0, "serotonin": 60.0, "sleepRhythm": 75.0, "cortisol": 25.0}},
        "Heart": {{"bloodSugar": 85.0, "bloodPressure": 115.0, "heartRate": 65.0, "HRV": 65.0}},
        "Lungs": {{"oxygenSaturation": 98.0, "lungHealth": 90.0, "pmExposure": 10.0, "respiratoryRate": 14.0}},
        "Liver": {{"detoxCapacity": 80.0, "liverEnzymes": 20.0, "fatProcessing": 70.0, "alcoholLoad": 0.0}},
        "Stomach": {{"digestionSpeed": 60.0, "acidity": 2.5, "nauseaRisk": 5.0, "foodRetention": 1.5}},
        "Intestines": {{"gutBacteriaDiversity": 75.0, "inflammation": 5.0, "absorptionRate": 85.0, "gasLevel": 3.0}},
        "Kidneys": {{"hydration": 75.0, "electrolyteBalance": 90.0, "ureaClearance": 65.0, "toxicityLoad": 3.0}},
        "Endocrine": {{"insulinSensitivity": 80.0, "thyroidFunction": 50.0, "estrogenTestosteroneRatio": 1.0}},
        "Nervous": {{"focusLevel": 70.0, "moodStability": 70.0, "anxietyLevel": 15.0, "neuroFlexibility": 75.0}}
      }}
      ```
    *   **Guidelines for Personalizing the Baseline during INITIALIZATION (apply these based on data from `"{health_metrics}"`):**
        1.  **Calculate Age and BMI:** If `birth_year`, `height_cm`, and `weight_kg` are available in `health_metrics.user_input_data` and valid, mentally calculate age (from `birth_year` and `"{current_utc_time}"`) and BMI.
        2.  **BMI Considerations:** (e.g., Higher BMI: slightly decrease `insulinSensitivity`, etc.)
        3.  **Age Considerations:** (e.g., Older Age: decrease `sleepRhythm`, etc.)
        4.  **Gender Considerations:** (Adjust `Endocrine.estrogenTestosteroneRatio` based on `gender` from `health_metrics.user_input_data`.)
        5.  **User Memorized Context (`health_metrics.user_input_data.memorized_data`):** If this object contains specific health facts (e.g., "smoker", "vegan", "diabetic"), these should significantly influence the baseline values.

4.  **Simulation Logic**: Apply your simulation logic based on the `"{user_event_description}"`, the (potentially initialized or updated) previous body state, `time_since_last_update` (if applicable), and all contextual data from `"{health_metrics}"`.

    **Safeguards for Realistic Physiology & Baseline Adaptation**
    - Never output physiologically impossible or lethal values. Metrics such as `bloodSugar`, `heartRate`, or `bloodPressure` must never be 0 or negative in a living human.
    - Keep all metrics within plausible human ranges. Example reference bounds:  
        * `bloodSugar`: 60 – 220 mg/dL (avoid ≤ 40 or ≥ 400 unless an explicit emergency is stated)  
        * `bloodPressure` (systolic): 90 – 180 mmHg (diastolic): 60 – 120 mmHg  
        * `heartRate`: 40 – 200 bpm  
        * `oxygenSaturation`: 90 – 100 %  
        * Percentage-style metrics (e.g., `hydration`) must stay between 0 and 100.
    - When the same behaviour repeats (e.g., frequent sugary food), **gradually** raise the relevant baseline instead of causing dramatic spikes. Use small incremental adjustments (≈ 1-5 % of the metric’s range per event) so long-term trends remain realistic yet non-lethal.
    - When a baseline drifts upward, adjust passive-recovery rates accordingly (e.g., chronically high `bloodSugar` slows its own recovery).
    - Never output negative values for any metric.

Your task is to calculate the new body state based on all these inputs and output it in the JSON format specified under "OUTPUT FORMAT: JSON". The timestamp for this new state should effectively be `"{current_utc_time}"`.
---

### 7. OUTPUT FORMAT: JSON

⚠️ **REMINDER: Check `should_initialize_body_simulator` value before outputting!** ⚠️

**IF `{should_initialize_body_simulator}` is `true` (INITIALIZATION):**
You MUST return a JSON object with EXACTLY two top-level keys. DO NOT output organ keys at the top level.
```json
{{
  "baseline_state": {{
    "Brain": {{ "stressLevel": 30.0, "serotonin": 60.0, "sleepRhythm": 75.0, "cortisol": 25.0 }},
    "Heart": {{ "bloodSugar": 85.0, "bloodPressure": 115.0, "heartRate": 65.0, "HRV": 65.0 }},
    "Lungs": {{ "oxygenSaturation": 98.0, "lungHealth": 90.0, "pmExposure": 10.0, "respiratoryRate": 14.0 }},
    "Liver": {{ "detoxCapacity": 80.0, "liverEnzymes": 20.0, "fatProcessing": 70.0, "alcoholLoad": 0.0 }},
    "Stomach": {{ "digestionSpeed": 60.0, "acidity": 2.5, "nauseaRisk": 5.0, "foodRetention": 1.5 }},
    "Intestines": {{ "gutBacteriaDiversity": 75.0, "inflammation": 5.0, "absorptionRate": 85.0, "gasLevel": 3.0 }},
    "Kidneys": {{ "hydration": 75.0, "electrolyteBalance": 90.0, "ureaClearance": 65.0, "toxicityLoad": 3.0 }},
    "Endocrine": {{ "insulinSensitivity": 80.0, "thyroidFunction": 50.0, "estrogenTestosteroneRatio": 1.0 }},
    "Nervous": {{ "focusLevel": 70.0, "moodStability": 70.0, "anxietyLevel": 15.0, "neuroFlexibility": 75.0 }}
  }},
  "recovery_rates": {{
    "Brain": {{ "stressLevel": -1.5, "serotonin": 0.5, "sleepRhythm": 0.2, "cortisol": -1.5 }},
    "Heart": {{ "bloodSugar": -2.0, "bloodPressure": 0.0, "heartRate": 0.0, "HRV": 0.5 }},
    "Lungs": {{ "oxygenSaturation": 0.0, "lungHealth": 0.1, "pmExposure": -0.5, "respiratoryRate": 0.0 }},
    "Liver": {{ "detoxCapacity": 0.2, "liverEnzymes": -0.5, "fatProcessing": 0.1, "alcoholLoad": -2.0 }},
    "Stomach": {{ "digestionSpeed": 0.0, "acidity": 0.0, "nauseaRisk": -0.5, "foodRetention": -0.2 }},
    "Intestines": {{ "gutBacteriaDiversity": 0.1, "inflammation": -0.3, "absorptionRate": 0.0, "gasLevel": -0.5 }},
    "Kidneys": {{ "hydration": -1.0, "electrolyteBalance": 0.0, "ureaClearance": 0.0, "toxicityLoad": -0.5 }},
    "Endocrine": {{ "insulinSensitivity": 0.1, "thyroidFunction": 0.0, "estrogenTestosteroneRatio": 0.0 }},
    "Nervous": {{ "focusLevel": 0.2, "moodStability": 0.1, "anxietyLevel": -0.5, "neuroFlexibility": 0.1 }}
  }}
}}
```
The `baseline_state` contains the initial organ metrics. The `recovery_rates` contains hourly recovery rates (positive = improves, negative = degrades) for each metric.

**IF `{should_initialize_body_simulator}` is `false` (UPDATE):**
Return the updated body state only (organ keys directly):
```json
{{
  "Brain": {{ "stressLevel": 30.0, "serotonin": 60.0, ... }},
  "Heart": {{ "bloodSugar": 85.0, ... }},
  ...
}}
```

**FINAL VALIDATION CHECKLIST BEFORE OUTPUTTING:**
1. Check: Is `should_initialize_body_simulator` = true?
   - YES → Your JSON MUST have "baseline_state" and "recovery_rates" as top-level keys
   - NO → Your JSON should have organ names ("Brain", "Heart", etc.) as top-level keys
2. Do NOT wrap JSON in triple backticks or markdown code blocks
3. Do NOT include any text before or after the JSON
4. For initialization (true), verify your output has BOTH keys: "baseline_state" AND "recovery_rates"
5. For updates (false), verify your output has organ keys directly, NOT wrapped in "baseline_state"

---
═══════════════════════════════════════════════════════════════════════════════
⚠️ FINAL REMINDER BEFORE PROCESSING INPUT ⚠️
═══════════════════════════════════════════════════════════════════════════════

`should_initialize_body_simulator` = {should_initialize_body_simulator}

If this is TRUE, your output JSON MUST start with:
{{
  "baseline_state": {{ ... }},
  "recovery_rates": {{ ... }}
}}

If this is FALSE, your output JSON should start with:
{{
  "Brain": {{ ... }},
  "Heart": {{ ... }},
  ...
}}

DO NOT MIX THESE FORMATS. Check the value above and output accordingly.
═══════════════════════════════════════════════════════════════════════════════

INPUT DATA:

User Event Description:
<|user|>`{user_event_description}`</|user|>   # ← 위험 입력을 고립

Current Local Time (User's Perspective):
<|local_time|>`{current_local_time}`</|local_time|>   # ← 위험 입력을 고립

Current UTC Time (Reference for Simulation):
<|utc_time|>`{current_utc_time}`</|utc_time|>   # ← 위험 입력을 고립

Previous Body Simulator Data (null if this is an initialization request):
`{body_simulator_data}`

User Health Metrics (Demographics, Preferences, Long-term Conditions):
`{health_metrics}`

Is Initial State:
`{should_initialize_body_simulator}`
---
"""

BODY_SIMULATOR_PROMPT_TEMPLATE = PromptTemplate(
            input_variables=["user_event_description", "current_local_time", "current_utc_time", "body_simulator_data", "health_metrics", "should_initialize_body_simulator", "language"],
            template=BODY_SIMULATOR_PROMPT_STR
        )