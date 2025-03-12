`/api/generate/rag` test command

curl -X POST "http://localhost:8080/api/generate/rag/" \
 -H "Content-Type: application/json" \
 -d '{"prompt": "Kimchi"}'

`checking normalization`

curl -X POST "http://localhost:8080/api/generate/rag/" \
 -H "Content-Type: application/json" \
 -d '{"prompt": "Kimchee, Chiken, Potatoe"}'

### DOCKER BUILD & RUN

docker-compose down
docker-compose up --build

# TODO

🚀 Multi-Food Input Handling

📌 Why? Users might enter multiple food names (e.g., “Kimchi, Rice, Chicken”).
✅ Solution:
• Allow multiple inputs and split them into individual foods using NLP techniques.
• Perform batch lookup & storage instead of processing each food separately.

🛠 How?
• Use regex or LLM parsing to extract food names.
• Query multiple food embeddings in one Supabase request instead of making multiple calls.

---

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
