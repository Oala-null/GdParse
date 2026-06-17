import os
from dotenv import load_dotenv

load_dotenv()

# DeepSeek API配置（OpenAI兼容接口）
DEEPSEEK_CONFIG = {
    "api_key": os.getenv("DEEPSEEK_API_KEY", ""),
    "base_url": os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    "model": os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),  # 默认模型名称
    "max_tokens": 4000,
    "temperature": 0.0,  # 学术任务使用低温度确保结果稳定
    "timeout": int(os.getenv("DEEPSEEK_TIMEOUT", "300"))  # 请求超时时间，单位：秒（增加到300秒=5分钟）
}

