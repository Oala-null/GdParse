import os
from dotenv import load_dotenv

load_dotenv()

# 豆包/火山方舟 API配置
DOUBAO_CONFIG = {
    "api_key": os.getenv("DOUBAO_API_KEY", "please_set_your_doubao_api_key"),
    "base_url": os.getenv("DOUBAO_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"),
    "model": os.getenv("DOUBAO_MODEL", "doubao-pro-128k"),
    "max_tokens": 4000,
    "temperature": 0.0,
    "timeout": int(os.getenv("DOUBAO_TIMEOUT", "300"))
}
