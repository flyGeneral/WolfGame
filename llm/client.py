"""LLM client wrapper — supports OpenAI-compatible and Anthropic-compatible providers.

PROTOCOL (from config) selects which SDK / wire format to use:
  - "openai"    : OpenAI Chat Completions  (DeepSeek；智谱 /api/paas/v4)
  - "anthropic" : Anthropic Messages API   (智谱 /api/anthropic —— Claude Code 走的这条，
                  可用 glm-5.2 / glm-4.7)
"""

from __future__ import annotations

from config import API_KEY, BASE_URL, MODEL, PROTOCOL, AI_TEMPERATURE, AI_MAX_TOKENS


class LLMClient:
    """Wraps the configured LLM provider."""

    def __init__(self):
        self.model = MODEL
        self.protocol = PROTOCOL
        if PROTOCOL == "anthropic":
            from anthropic import Anthropic
            # auth_token -> "Authorization: Bearer"，与 Claude Code 登录智谱的方式一致
            self._client = Anthropic(base_url=BASE_URL, auth_token=API_KEY)
        elif PROTOCOL == "openai":
            from openai import OpenAI
            self._client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
        else:
            raise ValueError(f"PROTOCOL={PROTOCOL!r} 不支持，请用 'openai' 或 'anthropic'。")

    def chat(self, system_prompt: str, user_message: str, max_tokens: int = AI_MAX_TOKENS) -> str:
        """Send a single-turn chat and return the response text."""
        if self.protocol == "anthropic":
            resp = self._client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=AI_TEMPERATURE,
                system=system_prompt,
                messages=[{"role": "user", "content": user_message}],
            )
            for block in resp.content or []:
                text = getattr(block, "text", None)
                if text:
                    return text
            return ""
        resp = self._client.chat.completions.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=AI_TEMPERATURE,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
        )
        return resp.choices[0].message.content

    async def chat_async(self, system_prompt: str, user_message: str, max_tokens: int = AI_MAX_TOKENS) -> str:
        """Async version of chat (runs the blocking SDK call in a thread)."""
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
