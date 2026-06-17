import os
from dotenv import load_dotenv

load_dotenv()

TAVILY_CONFIG = {
    "api_key": os.getenv("TAVILY_API_KEY", ""),
    "search_depth": "advanced",
    "max_results": 50
}
