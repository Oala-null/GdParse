import os
from dotenv import load_dotenv

load_dotenv()

PUBMED_CONFIG = {
    "api_key": os.getenv("PUBMED_API_KEY", ""),
    "email": os.getenv("PUBMED_EMAIL", "your-email@example.com"),
    "max_results": 100,
    "base_url": "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
}
