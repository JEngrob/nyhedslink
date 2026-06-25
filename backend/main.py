"""FastAPI application for Randers news scraper."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import List, Optional
from pathlib import Path
import json
import logging
from datetime import datetime
from urllib.parse import unquote

from backend.scraper import NewsScraper
from backend.config import DATA_DIR
from backend.models import NewsArticle
from backend.gemini_service import GeminiBacklinkService
from backend.page_scraper import PageScraper
from backend.sitemap_scraper import SitemapPageScraper
import threading

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Randers News Scraper API")

# Global state for scraping progress
scraping_progress = {
    "is_running": False,
    "current": 0,
    "total": 0,
    "scraped": 0,
    "failed": 0,
    "skipped": 0,
    "updated": 0,
    "current_url": None,
    "error": None
}
scraping_lock = threading.Lock()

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
    allow_origins=["http://localhost:3000", "http://localhost:3002", "http://localhost:5173", "http://localhost:5174"],  # React default ports
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/api/scrape-pages")
def scrape_all_pages(max_pages: int = 1000):
    """
    Start scraping all Randers.dk pages (not news articles).
    These pages are stored for later search/indexing.
    Pages are saved to data/pages/ directory.
    
    Args:
        max_pages: Maximum number of pages to crawl (default: 1000)
    
    Returns:
        Status message (crawling happens in background)
    """
    try:
        import threading
        
        def run_scraper():
            try:
                scraper = PageScraper()
                results = scraper.crawl_site(max_pages=max_pages)
                print(f"\nPage scraping complete: {results}")
            except Exception as e:
                print(f"\nPage scraping failed: {str(e)}")
                import traceback
                traceback.print_exc()
        
        # Run in background thread so it doesn't block the API
        thread = threading.Thread(target=run_scraper, daemon=True)
        thread.start()
        
        return {
            "status": "started",
            "message": f"Page crawling started in background (max {max_pages} pages). Check logs for progress.",
            "save_location": "data/pages/"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start page scraping: {str(e)}")



def read_root():
    """Root endpoint."""
    return {"message": "Randers News Scraper API"}


@app.post("/api/scrape")
def start_scraping(years: str = None):
    """
    Start scraping news articles from sitemap in background.
    
    Args:
        years: Comma-separated list of years to scrape (e.g., "2024,2025,2026").
               Default is None, which means scrape ALL years (no filter).
    
    Returns:
        Status message indicating scraping has started
    """
    global scraping_progress
    
    with scraping_lock:
        if scraping_progress["is_running"]:
            raise HTTPException(status_code=409, detail="Scraping is already running")
        
        # Reset progress
        scraping_progress = {
            "is_running": True,
            "current": 0,
            "total": 0,
            "scraped": 0,
            "failed": 0,
            "skipped": 0,
            "updated": 0,
            "current_url": None,
            "error": None
        }
    
    try:
        # Parse years parameter - if None or empty, use None to scrape all years
        year_list = None
        if years:
            year_list = [int(y.strip()) for y in years.split(',') if y.strip()]
            if not year_list:
                year_list = None
        
        def run_scraping():
            global scraping_progress
            try:
                scraper = NewsScraper()
                # Pass progress callback
                results = scraper.scrape_all(years=year_list, progress_callback=update_progress)
                
                with scraping_lock:
                    scraping_progress["is_running"] = False
                    scraping_progress["scraped"] = results.get("scraped", 0)
                    scraping_progress["failed"] = results.get("failed", 0)
                    scraping_progress["skipped"] = results.get("skipped", 0)
                    scraping_progress["updated"] = results.get("updated", 0)
            except Exception as e:
                with scraping_lock:
                    scraping_progress["is_running"] = False
                    scraping_progress["error"] = str(e)
                logger.error(f"Scraping failed: {e}", exc_info=True)
        
        # Start scraping in background thread
        thread = threading.Thread(target=run_scraping, daemon=True)
        thread.start()
        
        years_msg = ', '.join(map(str, year_list)) if year_list else "alle år"
        return {
            "status": "started",
            "message": f"Scraping started for years: {years_msg}"
        }
    except ValueError as e:
        with scraping_lock:
            scraping_progress["is_running"] = False
        raise HTTPException(status_code=400, detail=f"Invalid years parameter: {str(e)}")
    except Exception as e:
        with scraping_lock:
            scraping_progress["is_running"] = False
        raise HTTPException(status_code=500, detail=f"Failed to start scraping: {str(e)}")


def update_progress(current: int, total: int, url: str, scraped: int, failed: int, skipped: int, updated: int):
    """Update scraping progress."""
    global scraping_progress
    with scraping_lock:
        scraping_progress["current"] = current or 0
        scraping_progress["total"] = total or 0
        scraping_progress["current_url"] = url
        scraping_progress["scraped"] = scraped or 0
        scraping_progress["failed"] = failed or 0
        scraping_progress["skipped"] = skipped or 0
        scraping_progress["updated"] = updated or 0


@app.get("/api/scrape/status")
def get_scraping_status():
    """
    Get current scraping progress status.
    
    Returns:
        Current scraping progress information
    """
    global scraping_progress
    with scraping_lock:
        return {
            "is_running": scraping_progress["is_running"],
            "current": scraping_progress.get("current", 0) or 0,
            "total": scraping_progress.get("total", 0) or 0,
            "scraped": scraping_progress.get("scraped", 0) or 0,
            "failed": scraping_progress.get("failed", 0) or 0,
            "skipped": scraping_progress.get("skipped", 0) or 0,
            "updated": scraping_progress.get("updated", 0) or 0,
            "current_url": scraping_progress.get("current_url"),
            "error": scraping_progress.get("error"),
            "progress_percent": (scraping_progress.get("current", 0) / scraping_progress.get("total", 1) * 100) if scraping_progress.get("total", 0) > 0 else 0
        }


@app.get("/api/news")
def list_news(year: Optional[int] = None, month: Optional[int] = None):
    """
    List all scraped news articles.
    
    Args:
        year: Filter by year (optional)
        month: Filter by month (optional)
    
    Returns:
        List of news articles
    """
    articles = []
    
    if year and month:
        # Specific year/month
        news_dir = DATA_DIR / str(year) / f"{month:02d}"
        if news_dir.exists():
            for json_file in news_dir.glob("*.json"):
                try:
                    with open(json_file, 'r', encoding='utf-8') as f:
                        articles.append(json.load(f))
                except Exception as e:
                    print(f"Error reading {json_file}: {e}")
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
                            print(f"Error reading {json_file}: {e}")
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
                                print(f"Error reading {json_file}: {e}")
    
    # Sort articles by publication_date (newest first)
    def get_sort_key(article):
        """Get sort key for article based on publication_date."""
        pub_date = article.get("publication_date")
        if not pub_date:
            # If no publication date, use last_modified or scraped_at as fallback
            pub_date = article.get("last_modified") or article.get("scraped_at")
        if not pub_date:
            return datetime.min
        
        try:
            # Parse ISO format date string
            if 'T' in pub_date:
                return datetime.fromisoformat(pub_date.replace('Z', '+00:00'))
            else:
                return datetime.strptime(pub_date[:10], '%Y-%m-%d')
        except:
            return datetime.min
    
    articles.sort(key=get_sort_key, reverse=True)
    
    return {
        "count": len(articles),
        "articles": articles
    }


@app.get("/api/news/stats")
def get_stats():
    """Get statistics about scraped news."""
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
                    count = len(list(month_dir.glob("*.json")))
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
    """Get a specific news article by year, month, and filename."""
    # URL decode filename in case it's encoded
    filename = unquote(filename)
    filepath = DATA_DIR / str(year) / f"{month:02d}" / filename
    
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="Article not found")
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading article: {str(e)}")


@app.post("/api/news/{year}/{month}/{filename:path}/backlinks")
def generate_backlinks(year: int, month: int, filename: str):
    """
    Generate internal backlinks for a specific news article using Gemini with local page search.
    
    Uses local scraped pages (data/pages/) as candidates - all URLs are guaranteed to exist.
    Returns up to 5 backlinks, sorted by relevance.
    
    Args:
        year: Article year
        month: Article month
        filename: Article filename
    """
    # URL decode filename in case it's encoded
    filename = unquote(filename)
    filepath = DATA_DIR / str(year) / f"{month:02d}" / filename
    
    if not filepath.exists():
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
            raise HTTPException(status_code=400, detail="Article missing required fields")
        
        # Generate backlinks using local pages + Gemini
        service = GeminiBacklinkService()
        
        backlinks = service.generate_backlinks(
            article_title=article_title,
            article_teaser=article_teaser,
            article_content=article_content
        )
        
        # Handle case where no backlinks were found
        if len(backlinks) == 0:
            return {
                "status": "success",
                "provider": "gemini-local",
                "message": "No relevant backlinks found for this article.",
                "backlinks": [],
                "info": {
                    "source": "local_pages",
                    "note": "Searched local pages but found no relevant matches"
                }
            }
        
        # Save backlinks to article file
        service.save_backlinks_to_article(year, month, filename, backlinks)
        
        # Return backlinks
        return {
            "status": "success",
            "provider": "gemini-local",
            "message": f"Generated {len(backlinks)} backlink(s) from local pages",
            "backlinks": [bl.model_dump() for bl in backlinks],
            "info": {
                "source": "local_pages",
                "all_urls_verified": True,
                "note": "All URLs are from locally scraped pages - guaranteed to exist"
            }
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating backlinks: {str(e)}")


@app.post("/api/news/{year}/{month}/{filename:path}/external-backlinks")
def generate_external_backlinks(year: int, month: int, filename: str):
    """
    Generate external backlinks for a specific news article using Gemini with Google Search.
    
    Searches for external websites and resources that are highly relevant to the article.
    Returns up to 3 backlinks with high relevance scores (8+), sorted by relevance.
    
    Args:
        year: Article year
        month: Article month
        filename: Article filename
    """
    # URL decode filename in case it's encoded
    filename = unquote(filename)
    filepath = DATA_DIR / str(year) / f"{month:02d}" / filename
    
    if not filepath.exists():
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
            raise HTTPException(status_code=400, detail="Article missing required fields")
        
        # Generate external backlinks using Google Search + Gemini
        service = GeminiBacklinkService()
        
        external_backlinks = service.generate_external_backlinks(
            article_title=article_title,
            article_teaser=article_teaser,
            article_content=article_content
        )
        
        # Handle case where no external backlinks were found
        if len(external_backlinks) == 0:
            return {
                "status": "success",
                "provider": "gemini-google-search",
                "message": "No highly relevant external links found for this article.",
                "external_backlinks": [],
                "info": {
                    "source": "external_google_search",
                    "note": "Searched external sources but found no links with high relevance (8+)"
                }
            }
        
        # Save external backlinks to article file
        service.save_external_backlinks_to_article(year, month, filename, external_backlinks)
        
        # Return external backlinks
        return {
            "status": "success",
            "provider": "gemini-google-search",
            "message": f"Generated {len(external_backlinks)} external backlink(s)",
            "external_backlinks": [bl.model_dump() for bl in external_backlinks],
            "info": {
                "source": "external_google_search",
                "all_urls_verified": True,
                "note": "External links with high relevance (8+)"
            }
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating external backlinks: {str(e)}")


@app.post("/api/news/{year}/{month}/{filename:path}/backlinks-all")
def generate_all_backlinks(year: int, month: int, filename: str):
    """
    Generate both internal and external backlinks for a specific news article (parallel execution).
    
    This endpoint:
    1. Generates internal backlinks (from local randers.dk pages)
    2. Generates external backlinks (from Google Search) - in parallel
    3. Returns both results together
    
    Args:
        year: Article year
        month: Article month
        filename: Article filename
    """
    import threading
    
    # URL decode filename in case it's encoded
    filename = unquote(filename)
    filepath = DATA_DIR / str(year) / f"{month:02d}" / filename
    
    if not filepath.exists():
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
            raise HTTPException(status_code=400, detail="Article missing required fields")
        
        # Initialize service
        service = GeminiBacklinkService()
        
        # Storage for results
        results = {
            "backlinks": [],
            "external_backlinks": [],
            "errors": {
                "backlinks": None,
                "external_backlinks": None
            }
        }
        
        # Function to generate internal backlinks (runs in thread)
        def generate_internal():
            try:
                results["backlinks"] = service.generate_backlinks(
                    article_title=article_title,
                    article_teaser=article_teaser,
                    article_content=article_content
                )
            except Exception as e:
                results["errors"]["backlinks"] = str(e)
                logger.error(f"Error generating internal backlinks: {e}")
        
        # Function to generate external backlinks (runs in thread)
        def generate_external():
            try:
                results["external_backlinks"] = service.generate_external_backlinks(
                    article_title=article_title,
                    article_teaser=article_teaser,
                    article_content=article_content
                )
            except Exception as e:
                results["errors"]["external_backlinks"] = str(e)
                logger.error(f"Error generating external backlinks: {e}")
        
        # Start both threads in parallel
        thread_internal = threading.Thread(target=generate_internal, daemon=False)
        thread_external = threading.Thread(target=generate_external, daemon=False)
        
        thread_internal.start()
        thread_external.start()
        
        # Wait for both to complete
        thread_internal.join()
        thread_external.join()
        
        # Save both to article file in ONE operation to avoid race conditions
        service.save_all_backlinks_to_article(year, month, filename, results["backlinks"], results["external_backlinks"])
        
        # Prepare response
        response = {
            "status": "success",
            "message": f"Generated {len(results['backlinks'])} internal and {len(results['external_backlinks'])} external backlink(s)",
            "backlinks": [bl.model_dump() for bl in results["backlinks"]],
            "external_backlinks": [bl.model_dump() for bl in results["external_backlinks"]],
            "info": {
                "internal_source": "local_pages",
                "external_source": "google_search",
                "generated_in_parallel": True,
                "note": "Both internal and external backlinks were generated simultaneously"
            }
        }
        
        # Add error messages if any occurred
        if results["errors"]["backlinks"]:
            response["warnings"] = {"backlinks": results["errors"]["backlinks"]}
        if results["errors"]["external_backlinks"]:
            if "warnings" not in response:
                response["warnings"] = {}
            response["warnings"]["external_backlinks"] = results["errors"]["external_backlinks"]
        
        return response
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating backlinks: {str(e)}")


@app.post("/api/scrape-sitemap-pages")
def scrape_sitemap_pages(max_pages: int = 8000):
    """
    Start scraping all pages from sitemap.xml (more complete than link-crawling).
    These pages are stored for later search/indexing.
    Pages are saved to data/pages/ directory.
    
    Args:
        max_pages: Maximum number of pages to scrape from sitemap (default: 8000)
    
    Returns:
        Status message (scraping happens in background)
    """
    try:
        import threading
        
        def run_scraper():
            try:
                scraper = SitemapPageScraper()
                results = scraper.scrape_all_from_sitemap(max_pages=max_pages, skip_news=True)
                print(f"\nSitemap page scraping complete: {results}")
            except Exception as e:
                print(f"\nSitemap page scraping failed: {str(e)}")
                import traceback
                traceback.print_exc()
        
        # Run in background thread so it doesn't block the API
        thread = threading.Thread(target=run_scraper, daemon=True)
        thread.start()
        
        return {
            "status": "started",
            "message": f"Sitemap page scraping started in background (max {max_pages} pages). Check logs for progress.",
            "save_location": "data/pages/"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Sitemap page scraping failed to start: {str(e)}")
