import os
import json
import sys
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse

# Add parent directory to path so we can import backend
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.scraper import NewsScraper
from backend.config import DATA_DIR

def update_all_news():
    scraper = NewsScraper()
    
    # 1. Map existing files by URL
    print("Scanning existing news articles...")
    existing_articles = {} # url -> path
    for json_file in DATA_DIR.glob("**/*.json"):
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                url = data.get('url')
                if url:
                    existing_articles[url] = json_file
        except Exception as e:
            print(f"Error reading {json_file}: {e}")
            
    print(f"Found {len(existing_articles)} existing articles.")

    # 2. Get all URLs from sitemap
    print("Fetching URLs from sitemap...")
    sitemap_items = scraper.get_sitemap_urls() # Returns list of (url, lastmod)
    print(f"Found {len(sitemap_items)} news URLs in sitemap.")

    # 3. Process each URL
    scraped_count = 0
    moved_count = 0
    new_count = 0
    failed_count = 0
    
    total = len(sitemap_items)
    
    today = datetime.now().date().isoformat()
    
    for i, (url, lastmod) in enumerate(sitemap_items, 1):
        # Check if already processed today
        old_path = existing_articles.get(url)
        if old_path and old_path.exists():
            try:
                with open(old_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if data.get('scraped_at', '').startswith(today):
                        print(f"[{i}/{total}] Skipping (already updated today): {url}")
                        scraped_count += 1
                        continue
            except:
                pass

        print(f"[{i}/{total}] Processing: {url}")
        
        try:
            # Always scrape to get the latest date from HTML
            article = scraper.scrape_article(url, lastmod)
            
            if not article:
                # print(f"  -> Failed to scrape content")
                failed_count += 1
                continue
                
            # Determine new path
            new_path = scraper.save_article(article)
            scraped_count += 1
            
            # Check if it was moved
            old_path = existing_articles.get(url)
            if old_path:
                # Normalize paths for comparison
                old_path_abs = Path(old_path).absolute()
                new_path_abs = Path(new_path).absolute()
                
                if old_path_abs != new_path_abs:
                    print(f"  -> Moved: {old_path_abs.relative_to(DATA_DIR.parent)} -> {new_path_abs.relative_to(DATA_DIR.parent)}")
                    if old_path_abs.exists():
                        old_path_abs.unlink()
                    moved_count += 1
                else:
                    print(f"  -> Updated in place")
            else:
                print(f"  -> New article saved")
                new_count += 1
                
        except Exception as e:
            print(f"  -> Error: {e}")
            failed_count += 1

    print("\n" + "="*30)
    print("Update Complete!")
    print(f"Total processed:  {total}")
    print(f"Scraped/Updated: {scraped_count}")
    print(f"New articles:    {new_count}")
    print(f"Moved/Refactored: {moved_count}")
    print(f"Failed:          {failed_count}")
    print("="*30)

if __name__ == "__main__":
    update_all_news()
