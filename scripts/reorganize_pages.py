import os
import shutil
import sys
from pathlib import Path

# Add parent directory to path so we can import backend
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.sitemap_scraper import SitemapPageScraper
from backend.config import DATA_DIR

def reorganize_pages():
    pages_dir = DATA_DIR.parent / "pages"
    old_pages_dir = DATA_DIR.parent / "pages_old"
    
    print(f"Reorganizing pages in {pages_dir}...")
    
    # 1. Move current pages to backup
    if pages_dir.exists():
        if old_pages_dir.exists():
            shutil.rmtree(old_pages_dir)
        pages_dir.rename(old_pages_dir)
        print(f"Moved existing pages to {old_pages_dir}")
    
    # 2. Run sitemap scraper with new logic
    print("Starting sitemap page scraper (this may take a while)...")
    scraper = SitemapPageScraper()
    # We want to scrape ALL pages, skipping news as they are already handled
    results = scraper.scrape_all_from_sitemap(max_pages=15000, skip_news=True)
    
    print("\nScraping complete!")
    print(f"Results: {results}")
    
    # 3. Clean up backup if successful
    if results['crawled'] > 0:
        print(f"Successfully crawled {results['crawled']} pages. You can now safely delete {old_pages_dir}")
        # shutil.rmtree(old_pages_dir) # Better let the user decide or do it later
    else:
        print("Warning: No pages were crawled. Keeping backup.")

if __name__ == "__main__":
    reorganize_pages()
