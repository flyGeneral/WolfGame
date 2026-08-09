"""LLM client wrapper for DeepSeek API (OpenAI-compatible)."""

from __future__ import annotations

from openai import OpenAI

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, MODEL, AI_TEMPERATURE, AI_MAX_TOKENS


class LLMClient:
    """Wrapper around DeepSeek API for AI player calls."""

    def __init__(self):
        self.client = OpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url=DEEPSEEK_BASE_URL,
        )
        self.model = MODEL

    def chat(self, system_prompt: str, user_message: str, max_tokens: int = AI_MAX_TOKENS) -> str:
        """Send a single-turn chat and return the response text."""
        response = self.client.chat.completions.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=AI_TEMPERATURE,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
        )
        return response.choices[0].message.content

    async def chat_async(self, system_prompt: str, user_message: str, max_tokens: int = AI_MAX_TOKENS) -> str:
        """Async version of chat."""
        import asyncio
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self.chat, system_prompt, user_message, max_tokens)


# Singleton
_llm_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client
