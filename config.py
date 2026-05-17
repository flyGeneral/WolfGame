import os

# DeepSeek API
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
MODEL = "deepseek-chat"

# Game settings
TOTAL_PLAYERS = 12
ROLE_DISTRIBUTION = {
    "werewolf": 4,
    "villager": 4,
    "seer": 1,
    "witch": 1,
    "hunter": 1,
    "guard": 1,
}

# Output
LOG_DIR = "data/game_logs"

# AI settings
AI_TEMPERATURE = 0.8
AI_MAX_TOKENS = 512
