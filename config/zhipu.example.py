"""智谱 GLM provider 模板（不含 key，可安全提交）。

用法：  cp config/zhipu.example.py config/zhipu.py，然后在 config/zhipu.py 里填 key。

智谱两条通道（由 PROTOCOL 选择）：
  - anthropic (/api/anthropic)：Claude Code 走的这条，可用 glm-5.2 / glm-4.7（默认）
  - openai    (/api/paas/v4) ：glm-4-flash 免费；glm-4.6/5.x 需账号余额

模型名不要带 [1m] 后缀（glm-5.2[1m] 会报 modelCode不存在），直接用 glm-5.2。
"""

import os

PROVIDER_NAME = "智谱 GLM"
PROTOCOL = "anthropic"
ENV_VAR_NAME = "ANTHROPIC_AUTH_TOKEN"


def _load_key_from_env() -> str:
    for name in ("ANTHROPIC_AUTH_TOKEN", "ZHIPU_API_KEY", "ZHIPUAI_API_KEY"):
        val = os.environ.get(name, "").strip()
        if val:
            return val
    return ""


API_KEY = ""                       # 把 key 粘到这对引号里
API_KEY = API_KEY or _load_key_from_env()

BASE_URL = os.environ.get("ZHIPU_BASE_URL", "https://open.bigmodel.cn/api/anthropic")
MODEL = os.environ.get("ZHIPU_MODEL", "glm-5.2")
