"""LLM client wrapper — supports OpenAI-compatible and Anthropic-compatible providers.

PROTOCOL (from config) selects which SDK / wire format to use:
  - "openai"    : OpenAI Chat Completions  (DeepSeek；智谱 /api/paas/v4)
  - "anthropic" : Anthropic Messages API   (智谱 /api/anthropic —— Claude Code 走的这条，
                  可用 glm-5.2 / glm-4.7)
"""

from __future__ import annotations

import asyncio

from config import API_KEY, BASE_URL, MODEL, PROTOCOL, AI_TEMPERATURE, AI_MAX_TOKENS

# 单次请求读超时（秒）。glm-5.x 是思维链模型、偶发服务端挂起（连接保持但一直不返回
# 数据），默认 600s 读超时 + 2 次重试会把游戏卡住半小时。180s 覆盖正常长尾，超了就放弃。
READ_TIMEOUT = 180
# chat_async 的总硬超时（含 SDK 内部重试）。超时返回空串 → AI 玩家走兜底行为，游戏继续。
HARD_TIMEOUT = 300


class LLMClient:
    """Wraps the configured LLM provider."""

    def __init__(self):
        self.model = MODEL
        self.protocol = PROTOCOL
        if PROTOCOL == "anthropic":
            import httpx
            from anthropic import Anthropic
            # auth_token -> "Authorization: Bearer"，与 Claude Code 登录智谱的方式一致
            self._client = Anthropic(
                base_url=BASE_URL,
                auth_token=API_KEY,
                timeout=httpx.Timeout(connect=5.0, read=READ_TIMEOUT, write=60.0, pool=60.0),
                max_retries=1,
            )
        elif PROTOCOL == "openai":
            from openai import OpenAI
            self._client = OpenAI(
                api_key=API_KEY,
                base_url=BASE_URL,
                timeout=READ_TIMEOUT,
                max_retries=1,
            )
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
            # thinking 模型（glm-5.x）的回复 = thinking 块 + 多个 text 块，拼接全部正文。
            # 若预算被 thinking 耗尽（stop_reason=max_tokens 且无正文），加大预算重试一次。
            text = "".join(
                block.text for block in (resp.content or [])
                if getattr(block, "text", None)
            ).strip()
            if not text and resp.stop_reason == "max_tokens" and max_tokens < 8192:
                return self.chat(system_prompt, user_message, max_tokens * 2)
            return text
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
        """Async version of chat (runs the blocking SDK call in a thread).

        Hard-capped by HARD_TIMEOUT: on timeout/failure returns "" instead of
        raising, so the game keeps flowing (AI players have empty-response
        fallbacks; night actions degrade to "do nothing").
        """
        loop = asyncio.get_running_loop()
        try:
            return await asyncio.wait_for(
                loop.run_in_executor(None, self.chat, system_prompt, user_message, max_tokens),
                timeout=HARD_TIMEOUT,
            )
        except asyncio.TimeoutError:
            print(f"[LLM] 请求超时（{HARD_TIMEOUT}s），本回合跳过")
            return ""
        except Exception as e:  # noqa: BLE001 — network/API errors must not kill the game
            print(f"[LLM] 请求失败: {e}；本回合跳过")
            return ""


# Singleton
_llm_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client
