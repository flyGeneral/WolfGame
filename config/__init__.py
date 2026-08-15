"""WolfGame configuration.

切换 AI 提供方：直接改下面 ``LLM_PROVIDER`` 那一行（填 "zhipu" 或 "deepseek"），不需要 export。
各提供方的 key / 协议 / 模型 / 接口在 config/zhipu.py 和 config/deepseek.py 里。

智谱有两条通道（由各 provider 的 PROTOCOL 决定）：
  - Anthropic 兼容 (/api/anthropic)：Claude Code 走的这条，可用 glm-5.2 / glm-4.7
  - OpenAI   兼容 (/api/paas/v4) ：glm-4-flash 免费；glm-4.6/5.x 需账号余额
默认 config/zhipu.py 走 Anthropic 通道，即与 Claude Code 相同。
"""

# =========================================================================
#  👉 在这里选择 AI 提供方：  智谱填 "zhipu"   /   DeepSeek 填 "deepseek"
# =========================================================================
LLM_PROVIDER = "zhipu"


def _load_provider(module: str):
    """Import a provider module; give a friendly hint if its (gitignored) file is missing."""
    try:
        from importlib import import_module
        mod = import_module(f".{module}", __package__)
    except ModuleNotFoundError:
        raise SystemExit(
            f"未找到 config/{module}.py（里面有你的 API key，已被 git 忽略以防泄露）。\n"
            f"请先复制模板：  cp config/{module}.example.py config/{module}.py\n"
            f"然后在 config/{module}.py 里填入你的 key。"
        )
    return (
        mod.API_KEY,
        mod.BASE_URL,
        mod.MODEL,
        mod.PROVIDER_NAME,
        mod.ENV_VAR_NAME,
        getattr(mod, "PROTOCOL", "openai"),
    )


if LLM_PROVIDER == "zhipu":
    API_KEY, BASE_URL, MODEL, PROVIDER_NAME, ENV_VAR_NAME, PROTOCOL = _load_provider("zhipu")
elif LLM_PROVIDER == "deepseek":
    API_KEY, BASE_URL, MODEL, PROVIDER_NAME, ENV_VAR_NAME, PROTOCOL = _load_provider("deepseek")
else:
    raise ValueError(
        f"LLM_PROVIDER={LLM_PROVIDER!r} 不支持。请填 'zhipu' 或 'deepseek'。"
    )

# ===== Game settings =====
TOTAL_PLAYERS = 12
ROLE_DISTRIBUTION = {
    "werewolf": 4,
    "villager": 4,
    "seer": 1,
    "witch": 1,
    "hunter": 1,
    "guard": 1,
}

# ===== Output =====
LOG_DIR = "data/game_logs"

# ===== AI generation settings =====
AI_TEMPERATURE = 0.8
# 注意：glm-5.x 走 Anthropic 通道时会先输出 thinking 块（思维链），thinking 也占
# max_tokens 预算。预算太小（如 512）会导致正文为空 → 玩家"没发言"。2048 足够
# thinking + 正文（实测一回合约 300-600 tokens）。
AI_MAX_TOKENS = 2048
