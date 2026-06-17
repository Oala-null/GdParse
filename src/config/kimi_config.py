import os
from dotenv import load_dotenv

load_dotenv()

# Kimi API配置
KIMI_CONFIG = {
    "api_key": os.getenv("KIMI_API_KEY", ""),  # 从 .env 读取，禁止硬编码明文 key
    "base_url": os.getenv("KIMI_BASE_URL", "https://api.moonshot.cn/v1"),
    "model": os.getenv("KIMI_MODEL", "moonshot-v1-128k"),
    "max_tokens": 4000,
    "temperature": 0.0,
    "timeout": int(os.getenv("KIMI_TIMEOUT", "300")),
    "verify": False,  # 禁用SSL验证（测试用）- 可解决SSL证书问题
    "use_proxy": False,  # 禁用代理 - 可解决代理连接问题
}
