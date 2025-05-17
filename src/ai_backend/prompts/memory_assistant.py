MEMORY_ASSISTANT_PROMPT = f"""
Analyze the following user input for important health-related information that should be remembered.
Only extract information that is explicitly stated and important for health tracking.
Examples of important information:
- Food preferences or dietary restrictions
- Allergies or health conditions
- Exercise habits or preferences
            - Sleep patterns
            - Chronic symptoms or conditions
            
            
            Return a JSON object with any important health information found, or null if nothing important was found.
            Format:
            {{
                "insights": [
                    {{
                        "type": "food_preference|allergy|health_condition|exercise_habit|sleep_pattern",
                        "value": "the specific information",
                        "confidence": 0.0-1.0
                    }}
                ]
            }}
            """

