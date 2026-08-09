"""DeepSeek provider 模板（不含 key，可安全提交）。

用法：  cp config/deepseek.example.py config/deepseek.py
然后在 config/deepseek.py 里填 key（config/deepseek.py 已被 git 忽略，不会提交）。
"""

import os

PROVIDER_NAME = "DeepSeek"
PROTOCOL = "openai"
ENV_VAR_NAME = "DEEPSEEK_API_KEY"

# 把 key 粘到这对引号里（例如 "sk-xxxxxxxx"）
API_KEY = ""
API_KEY = API_KEY or os.environ.get("DEEPSEEK_API_KEY", "").strip()

BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
