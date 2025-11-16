`/api/generate/rag` test command

curl -X POST "http://localhost:8080/api/generate/rag/" \
 -H "Content-Type: application/json" \
 -d '{"prompt": "Kimchi"}'

`checking normalization`

curl -X POST "http://localhost:8080/api/generate/rag/" \
 -H "Content-Type: application/json" \
 -d '{"prompt": "Kimchee, Chiken and Potatoe"}'

### DOCKER BUILD & RUN

docker-compose down
docker-compose up --build

# TODO

🚀 AI-Based Portion Estimation

📌 Why? Just knowing food name isn’t enough—users eat different portions.
✅ Solution:
• Implement portion-based nutrition calculations:
• Default: 100g per food
• User-defined: “1 bowl of rice” → AI estimates weight (e.g., 200g)

🛠 How?
• Train a portion estimation model using OpenAI function calling or custom rules.
• Store food weight per serving in Supabase and adjust results dynamically.

---

🚀 4. Personalization & User Preferences

📌 Why? Users have different dietary needs (low-carb, high-protein, etc.)
✅ Solution:
• Add personalized food recommendations based on their history.
• Store user profiles (e.g., vegan, keto, high-protein) in Supabase.
• If a food is high in calories, suggest lower-calorie alternatives.
• If a user is allergic, suggest safe substitutes (e.g., “Almond milk instead of cow milk”).

🛠 How?
• When a user queries food, return nutritional insights relevant to their diet.
• Suggest alternative foods based on preferences (e.g., “Tofu instead of Beef for vegans”).
• Store food category embeddings (e.g., “Dairy” → milk, cheese, butter).
• Use AI to recommend category-based substitutes.

---

🚀 Meal & Recipe Generation

📌 Why? Users might want entire meals, not just one food item.
✅ Solution:
• Generate AI-powered meal plans based on user input.
• Store predefined meals & recipes in Supabase with vector embeddings.

🛠 How?
• Use LLM to suggest recipes based on available foods.
• Store common meal embeddings (e.g., “Bibimbap” → rice + veggies + egg).

# Backburner but todo

🚀 Automatic Data Enrichment

📌 Why? Some foods may lack details when stored in Supabase.
✅ Solution:
• If nutrition data is missing, automatically fetch from Open Food Facts API.
• Use LLM to fill missing gaps (e.g., vitamin content, benefits).

🛠 How?
• Run a background process that enriches food data after storing it in Supabase.
• Cross-check multiple sources before adding data.

---

3. User Profiles & Personalization
   • Dietary Preferences & Goals:
   Allow users to create profiles with information like dietary restrictions, fitness goals, or allergies.
   • Personalized Recommendations:
   Tailor nutritional advice and food suggestions based on user profiles and historical data.

4. Enhanced Data Integration & Enrichment
   • External API Integrations:
   Connect to nutrition APIs (e.g., Edamam, USDA) to enrich or validate your stored nutritional data.
   • Multi-Source Aggregation:
   Combine data from Supabase with other databases to offer more comprehensive insights.

5. Visual & Voice Input
   • Image Recognition Integration:
   Integrate lightweight on-device image recognition (e.g., using TensorFlow Lite) to allow users to snap a photo of their meal, which is then processed by your backend.
   • Voice Input:
   Enable voice commands so users can speak their food entries, which are then transcribed and processed.

---

FEATURES TO MAKE

1. Recipe & Meal Planning
   • Meal Generation:
   Use your AI to generate meal plans or recipes based on nutritional data and user preferences.
   • Food Substitution:
   Offer suggestions for healthier alternatives if the nutritional profile of an entered food isn’t optimal.

2. Multi-turn Conversation & Memory
   • Contextual Memory:
   Store previous interactions to provide personalized and coherent responses over multiple turns.
   • Session-Based Context:
   Allow users to resume conversations and use prior context for richer, tailored nutrition advice.

3. Interactive Dashboard & Analytics
   • Usage Analytics:
   Build a dashboard that shows users trends over time, such as daily calorie intake, macronutrient breakdown, and popular food items.
   • Data Visualization:
   Include charts and graphs to help users visualize their nutrition and dietary habits.


# 11/15
language 받아서 prompt 에 넣기.