BODY_SIMULATOR_PROMPT = """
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

    이 시뮬레이터는 몸을 ‘살아있는 유기체’로 감각적으로 경험하도록 설계된 시스템입니다.
"""