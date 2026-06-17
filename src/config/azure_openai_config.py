import os
from dotenv import load_dotenv

load_dotenv()

# Azure OpenAI API配置
AZURE_OPENAI_CONFIG = {
    "api_key": os.getenv("AZURE_OPENAI_API_KEY", "please_set_your_azure_api_key"),
    "base_url": os.getenv("AZURE_OPENAI_BASE_URL", "https://your-resource.openai.azure.com"),
    "api_version": os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01"),
    "model": os.getenv("AZURE_OPENAI_MODEL", "gpt-4o"),  # 默认使用GPT-4o
    "deployment": os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"),
    "max_tokens": 4000,
    "temperature": 0.0,
    "timeout": int(os.getenv("AZURE_OPENAI_TIMEOUT", "300"))
}

# GPT-5 单独配置（如果可用）
GPT5_CONFIG = {
    "api_key": os.getenv("GPT5_API_KEY", os.getenv("AZURE_OPENAI_API_KEY", "please_set_your_gpt5_api_key")),
    "base_url": os.getenv("GPT5_BASE_URL", os.getenv("AZURE_OPENAI_BASE_URL", "https://your-resource.openai.azure.com")),
    "api_version": os.getenv("GPT5_API_VERSION", os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01")),
    "model": os.getenv("GPT5_MODEL", "gpt-5"),
    "deployment": os.getenv("GPT5_DEPLOYMENT", "gpt-5"),
    "max_tokens": 4000,
    "temperature": 0.0,
    "timeout": int(os.getenv("GPT5_TIMEOUT", "300"))
}
