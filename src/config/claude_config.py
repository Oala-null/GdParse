import os
from dotenv import load_dotenv

load_dotenv()

# Claude API配置
CLAUDE_CONFIG = {
    "api_key": os.getenv("CLAUDE_API_KEY", "please_set_your_claude_api_key"),
    "base_url": os.getenv("CLAUDE_BASE_URL", "https://api.anthropic.com"),
    "model": os.getenv("CLAUDE_MODEL", "claude-3-5-sonnet-20241022"),
    "max_tokens": 4000,
    "temperature": 0.0,
    "timeout": int(os.getenv("CLAUDE_TIMEOUT", "300"))
}
