import os
from dotenv import load_dotenv

load_dotenv()

# 智谱 AI GLM API配置
GLM_CONFIG = {
    "api_key": os.getenv("GLM_API_KEY", "please_set_your_glm_api_key"),
    "base_url": os.getenv("GLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4"),
    "model": os.getenv("GLM_MODEL", "glm-4"),
    "max_tokens": 4000,
    "temperature": 0.0,
    "timeout": int(os.getenv("GLM_TIMEOUT", "300"))
}
