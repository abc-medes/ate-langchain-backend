import re, json, httpx, os
from ai_backend.prompts.health_assistant import HEALTH_ASSISTANT_PROMPT
from supabase import create_client
from ai_backend.config import SUPABASE_PRIVATE_KEY, SUPABASE_URL
from langchain_openai import  ChatOpenAI
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from ai_backend.prompts.vector_store import VectorStore

supabase_client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)
llm = ChatOpenAI(model_name="gpt-5-nano", temperature=0.5)

embeddings = OpenAIEmbeddings()

class ChatUtils:

    OPENAI_MODERATION_URL = "https://api.openai.com/v1/moderations"
    OPENAI_KEY = os.getenv("OPENAI_API_KEY")

    @staticmethod
    def sanitize_user_input(text: str) -> str:
        """ role 태그·백틱·코드블럭 등 LLM 구조 교란 패턴 제거 """
        # 1) 코드블럭 제거
        text = re.sub(r"```[\s\S]+?```", "", text)
        # 2) 역할 태그 제거
        text = re.sub(r"\b(Assistant|System|User):", "", text, flags=re.I)
        # 3) 기타 위험 토큰 치환
        return text.strip()

    @staticmethod
    async def is_prompt_attack(text: str) -> bool:
        """OpenAI Moderation 엔드포인트로 prompt-attack 여부 판단"""
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                ChatUtils.OPENAI_MODERATION_URL,
                headers={"Authorization": f"Bearer {ChatUtils.OPENAI_KEY}"},
                json={"input": text},
                timeout=10,
            )
        flagged = resp.json()["results"][0]["flagged"]
        return flagged