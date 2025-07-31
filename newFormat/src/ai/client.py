import asyncio
import logging
from typing import List, Dict
from openai import OpenAI

from src.config.settings import settings

logger = logging.getLogger("ai.client")

# instantiate underlying client (Deepseek/OpenAI-compatible)
client = OpenAI(api_key=settings.DEEPSEEK_API_KEY, base_url=settings.DEEPSEEK_API_URL)

class AIClient:
    def __init__(self):
        self.conversation_history: List[Dict[str, str]] = []
        self.system_prompt = "You are a helpful assistant for project managers using Redmine."

    async def reset_for_new_project(self, formatted_prompt: str):
        self.conversation_history = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": formatted_prompt},
        ]

    async def ask(self) -> str:
        try:
            response = await asyncio.to_thread(
                client.chat.completions.create,
                model="deepseek-chat",
                messages=self.conversation_history,
                stream=False,
            )
            ai_content = response.choices[0].message.content
            self.conversation_history.append({"role": "assistant", "content": ai_content})
            return ai_content
        except Exception as e:
            logger.error("AI call failed: %s", e, exc_info=True)
            raise

    async def follow_up(self, question: str) -> str:
        self.conversation_history.append({"role": "user", "content": question})
        return await self.ask()
