"""FastAPI application for Randers news scraper with security enhancements."""
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import Optional
import json
from urllib.parse import unquote

from backend.scraper import NewsScraper
from backend.config import DATA_DIR, CORS_ORIGINS, MAX_REQUEST_SIZE
from backend.openai_service import OpenAIBacklinkService
from backend.logging_config import setup_logging, get_logger
from backend.utils import get_sort_key_from_article
from backend.security import (
    validate_filename,
    validate_year,
    validate_month,
    validate_article_path,
    verify_api_key,
)

# Initialize logging
setup_logging()
logger = get_logger(__name__)

app = FastAPI(title="Randers News Scraper API")

logger.info("Starting Randers News Scraper API")


# Request size limiting middleware
@app.middleware("http")
async def limit_upload_size(request: Request, call_next):
    """Limit request body size to prevent memory exhaustion."""
    if request.method in ['POST', 'PUT', 'PATCH']:
        if 'content-length' in request.headers:
            content_length = int(request.headers['content-length'])
            if content_length > MAX_REQUEST_SIZE:
                logger.warning(f"Request too large: {content_length} bytes")
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request too large (max {MAX_REQUEST_SIZE} bytes)"}
                )
    response = await call_next(request)
    return response


# Ensure UTF-8 encoding for all responses
@app.middleware("http")
async def add_charset_header(request, call_next):
    response = await call_next(request)
    if response.headers.get("content-type", "").startswith("application/json"):
        response.headers["content-type"] = "application/json; charset=utf-8"
    return response


# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],  # Only needed methods
    allow_headers=["Content-Type", "X-API-Key", "Authorization"],
)


@app.get("/")
def read_root():
    """Root endpoint."""
    return {"message": "Randers News Scraper API", "version": "2.0.0"}


@app.post("/api/scrape")
def start_scraping(api_key: str = Depends(verify_api_key)):
    """
    Start scraping news articles from sitemap.

    Requires API key authentication via X-API-Key header.

    Security: Protected endpoint - requires API key if REQUIRE_API_KEY=true
    """
    logger.info("Scraping started via API")
    try:
        scraper = NewsScraper()
        results = scraper.scrape_all()
        logger.info(f"Scraping completed: {results}")
        return {
            "status": "success",
            "message": "Scraping completed",
            "results": results
        }
    except Exception as e:
        logger.error(f"Scraping failed: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Scraping failed: {str(e)}")


@app.get("/api/news")
def list_news(year: Optional[int] = None, month: Optional[int] = None):
    """
    List all scraped news articles.

    Args:
        year: Filter by year (1970-2100)
        month: Filter by month (1-12)

    Returns:
        List of news articles with error information if any

    Security: Input validation on year and month parameters
    """
    # Validate input parameters
    if year is not None:
        validate_year(year)
    if month is not None:
        validate_month(month)

    articles = []
    errors = []

    if year and month:
        # Specific year/month
        news_dir = DATA_DIR / str(year) / f"{month:02d}"
        if news_dir.exists():
            for json_file in news_dir.glob("*.json"):
                try:
                    with open(json_file, 'r', encoding='utf-8') as f:
                        articles.append(json.load(f))
                except Exception as e:
                    logger.error(f"Error reading {json_file}: {e}")
                    errors.append({"file": str(json_file), "error": str(e)})
    elif year:
        # All months in year
        year_dir = DATA_DIR / str(year)
        if year_dir.exists():
            for month_dir in year_dir.iterdir():
                if month_dir.is_dir():
                    for json_file in month_dir.glob("*.json"):
                        try:
                            with open(json_file, 'r', encoding='utf-8') as f:
                                articles.append(json.load(f))
                        except Exception as e:
                            logger.error(f"Error reading {json_file}: {e}")
                            errors.append({"file": str(json_file), "error": str(e)})
    else:
        # All articles
        for year_dir in DATA_DIR.iterdir():
            if year_dir.is_dir() and year_dir.name.isdigit():
                for month_dir in year_dir.iterdir():
                    if month_dir.is_dir():
                        for json_file in month_dir.glob("*.json"):
                            try:
                                with open(json_file, 'r', encoding='utf-8') as f:
                                    articles.append(json.load(f))
                            except Exception as e:
                                logger.error(f"Error reading {json_file}: {e}")
                                errors.append({"file": str(json_file), "error": str(e)})

    # Sort articles by publication_date (newest first)
    articles.sort(key=get_sort_key_from_article, reverse=True)

    # If all files failed to read, return error
    if errors and not articles:
        logger.error(f"Failed to read all articles: {len(errors)} errors")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to read articles. Check logs for details."
        )

    response = {
        "count": len(articles),
        "articles": articles
    }

    # Include error information if there were any
    if errors:
        response["errors"] = errors[:10]  # Limit to first 10 errors
        response["error_count"] = len(errors)
        logger.warning(f"Returned {len(articles)} articles with {len(errors)} errors")

    return response


@app.get("/api/news/stats")
def get_stats():
    """
    Get statistics about scraped news.

    Returns counts of articles by year and month.
    """
    stats = {}
    total_articles = 0

    for year_dir in DATA_DIR.iterdir():
        if year_dir.is_dir() and year_dir.name.isdigit():
            year = year_dir.name
            stats[year] = {}
            year_total = 0

            for month_dir in year_dir.iterdir():
                if month_dir.is_dir():
                    month = month_dir.name
                    # Use generator expression for efficiency
                    count = sum(1 for _ in month_dir.glob("*.json"))
                    stats[year][month] = count
                    year_total += count

            stats[year]['total'] = year_total
            total_articles += year_total

    return {
        "total_articles": total_articles,
        "by_year_month": stats
    }


@app.get("/api/news/{year}/{month}/{filename:path}")
def get_article(year: int, month: int, filename: str):
    """
    Get a specific news article by year, month, and filename.

    Security: Path traversal protection - filename is validated to prevent
              directory traversal attacks. Supports both encoded and decoded filenames.

    Args:
        year: Article year (validated)
        month: Article month (validated)
        filename: Article filename (validated against path traversal)

    Returns:
        Article JSON data

    Raises:
        HTTPException 400: Invalid parameters or path traversal attempt
        HTTPException 404: Article not found
        HTTPException 500: Corrupted article file or read error
    """
    # URL decode filename in case it's encoded
    filename = unquote(filename)

    # SECURITY: Validate and construct safe path
    # This prevents path traversal attacks like ../../../etc/passwd
    filepath = validate_article_path(year, month, filename)

    if not filepath.exists():
        logger.warning(f"Article not found: {filepath}")
        raise HTTPException(status_code=404, detail="Article not found")

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            article = json.load(f)
            logger.debug(f"Article retrieved: {filepath}")
            return article
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in article {filepath}: {e}")
        raise HTTPException(status_code=500, detail="Corrupted article file")
    except Exception as e:
        logger.error(f"Error reading article {filepath}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error reading article: {str(e)}")


@app.post("/api/news/{year}/{month}/{filename:path}/backlinks")
def generate_backlinks(year: int, month: int, filename: str, api_key: str = Depends(verify_api_key)):
    """
    Generate backlinks for a specific news article using OpenAI.

    Security:
    - Protected endpoint - requires API key if REQUIRE_API_KEY=true
    - Path traversal protection on filename parameter
    - Input validation on year and month

    Args:
        year: Article year (validated)
        month: Article month (validated)
        filename: Article filename (validated against path traversal)
        api_key: API key from X-API-Key header

    Returns:
        Generated backlinks and status

    Raises:
        HTTPException 400: Invalid parameters or missing required fields
        HTTPException 401: Invalid or missing API key
        HTTPException 404: Article not found
        HTTPException 500: OpenAI API error or file write error
    """
    # URL decode filename in case it's encoded
    filename = unquote(filename)

    # SECURITY: Validate and construct safe path
    filepath = validate_article_path(year, month, filename)

    if not filepath.exists():
        logger.warning(f"Article not found for backlink generation: {filepath}")
        raise HTTPException(status_code=404, detail="Article not found")

    try:
        # Read article data
        with open(filepath, 'r', encoding='utf-8') as f:
            article_data = json.load(f)

        # Extract article information
        article_title = article_data.get("title", "")
        article_teaser = article_data.get("teaser", "")
        article_content = article_data.get("content_markdown", "")

        if not article_title or not article_content:
            logger.warning(f"Article missing required fields: {filepath}")
            raise HTTPException(status_code=400, detail="Article missing required fields")

        # Generate backlinks
        logger.info(f"Generating backlinks for: {article_title}")
        service = OpenAIBacklinkService()
        backlinks = service.generate_backlinks(
            article_title=article_title,
            article_teaser=article_teaser,
            article_content=article_content
        )

        # Save backlinks to article file
        service.save_backlinks_to_article(year, month, filename, backlinks)

        # Return backlinks
        return {
            "status": "success",
            "message": f"Generated {len(backlinks)} backlinks",
            "backlinks": [bl.dict() for bl in backlinks]
        }

    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"Validation error: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError as e:
        logger.error(f"File not found: {e}")
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error generating backlinks: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error generating backlinks: {str(e)}")
