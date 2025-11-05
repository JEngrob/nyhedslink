"""Configuration settings for the Randers news scraper."""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Base directory for the project
BASE_DIR = Path(__file__).parent.parent

# Data directory for storing scraped news
DATA_DIR = BASE_DIR / "data" / "news"

# Sitemap URL
SITEMAP_URL = "https://www.randers.dk/sitemap.xml"

# Base URL for Randers website
BASE_URL = "https://www.randers.dk"

# OpenAI configuration
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")  # Default to gpt-4o

# Scraping configuration
MAX_SCRAPE_LIMIT = int(os.getenv("MAX_SCRAPE_LIMIT", "100"))

# API configuration
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))

# Logging configuration
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# Security configuration
API_KEY = os.getenv("API_KEY")
REQUIRE_API_KEY = os.getenv("REQUIRE_API_KEY", "false").lower() == "true"
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",")
MAX_REQUEST_SIZE = int(os.getenv("MAX_REQUEST_SIZE", "10485760"))  # 10MB default

# Rate limiting (requests per minute)
RATE_LIMIT_SCRAPE = int(os.getenv("RATE_LIMIT_SCRAPE", "10"))
RATE_LIMIT_BACKLINKS = int(os.getenv("RATE_LIMIT_BACKLINKS", "60"))

# Timeout configuration (seconds)
SITEMAP_TIMEOUT = int(os.getenv("SITEMAP_TIMEOUT", "30"))
ARTICLE_TIMEOUT = int(os.getenv("ARTICLE_TIMEOUT", "30"))

# Prompt template directory
PROMPTS_DIR = BASE_DIR / "backend" / "prompts"

# Logs directory
LOGS_DIR = BASE_DIR / "logs"

# Ensure directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
PROMPTS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

