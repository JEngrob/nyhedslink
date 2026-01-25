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

# Pages directory for storing scraped randers.dk pages (for backlink search)
PAGES_DIR = BASE_DIR / "data" / "pages"

# Sitemap URL
SITEMAP_URL = "https://www.randers.dk/sitemap.xml"

# Base URL for Randers website
BASE_URL = "https://www.randers.dk"

# Gemini configuration (only provider)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")  # Gemini 2.0 Flash for structured outputs

# Prompt template directory
PROMPTS_DIR = BASE_DIR / "backend" / "prompts"

# Ensure data directory exists
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Ensure prompts directory exists
PROMPTS_DIR.mkdir(parents=True, exist_ok=True)

