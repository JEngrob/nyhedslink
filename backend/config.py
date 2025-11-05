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
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")  # Default to gpt-4o, try gpt-5.0 if available

# Prompt template directory
PROMPTS_DIR = BASE_DIR / "backend" / "prompts"

# Ensure data directory exists
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Ensure prompts directory exists
PROMPTS_DIR.mkdir(parents=True, exist_ok=True)

