"""Scraper for all pages using sitemap URLs."""
import json
import requests
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import List, Tuple, Dict, Set
from bs4 import BeautifulSoup
from html2text import HTML2Text
import html as html_module

from backend.config import BASE_URL, DATA_DIR


class SitemapPageScraper:
    """Scraper that fetches all URLs from sitemap and scrapes them."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        # Use connection pooling
        adapter = requests.adapters.HTTPAdapter(pool_connections=10, pool_maxsize=10)
        self.session.mount('https://', adapter)
        self.session.mount('http://', adapter)
        
        self.pages_dir = DATA_DIR.parent / "pages"
        self.pages_dir.mkdir(parents=True, exist_ok=True)
        self.start_time = time.time()
    
    def get_sitemap_urls(self) -> List[str]:
        """Fetch all URLs from sitemap.xml"""
        print("[SitemapPageScraper] Fetching sitemap URLs...")
        sys.stdout.flush()
        
        try:
            sitemap_url = f"{BASE_URL}/sitemap.xml"
            response = self.session.get(sitemap_url, timeout=30)
            response.raise_for_status()
            
            # Parse XML
            root = ET.fromstring(response.content)
            namespace = {'ns': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
            
            urls = []
            for url_elem in root.findall('ns:url', namespace):
                loc = url_elem.find('ns:loc', namespace)
                if loc is not None and loc.text:
                    urls.append(loc.text)
            
            print(f"[SitemapPageScraper] Found {len(urls)} URLs in sitemap")
            sys.stdout.flush()
            return urls
        
        except Exception as e:
            print(f"[SitemapPageScraper] Error fetching sitemap: {e}")
            sys.stdout.flush()
            return []
    
    def scrape_all_from_sitemap(self, max_pages: int = 10000, skip_news: bool = True) -> Dict:
        """
        Scrape all pages from sitemap URLs.
        
        Args:
            max_pages: Maximum number of pages to scrape
            skip_news: Skip news URLs (already handled by news scraper)
        
        Returns:
            Dictionary with results
        """
        print(f"[SitemapPageScraper] Starting scrape: max_pages={max_pages}, skip_news={skip_news}")
        sys.stdout.flush()
        
        # Get all URLs from sitemap
        sitemap_urls = self.get_sitemap_urls()
        
        # Skip news URLs if requested
        if skip_news:
            sitemap_urls = [url for url in sitemap_urls if '/nyheder/' not in url and '/nyhedsarkiv/' not in url]
        
        crawled = 0
        failed = 0
        skipped = 0
        batch_size = 50
        
        for url in sitemap_urls[:max_pages]:
            # Skip certain patterns
            skip_patterns = ['/search', '/api/', '/admin', '.pdf', '.docx']
            if any(p in url for p in skip_patterns):
                skipped += 1
                continue
            
            try:
                response = self.session.get(url, timeout=15)
                response.raise_for_status()
                
                soup = BeautifulSoup(response.content, 'html.parser')
                title = self._extract_title(soup)
                content = self._extract_content(soup)
                
                if content and len(content) > 50:
                    page_data = {
                        'url': url,
                        'title': title,
                        'content_markdown': content,
                        'scraped_at': datetime.now().isoformat(),
                        'content_length': len(content)
                    }
                    
                    self._save_page(url, page_data)
                    crawled += 1
                    
                    # Progress output every batch
                    if crawled % batch_size == 0:
                        elapsed = time.time() - self.start_time
                        rate = crawled / elapsed if elapsed > 0 else 0
                        print(f"[SitemapPageScraper] Progress: {crawled}/{len(sitemap_urls[:max_pages])} pages | {rate:.1f} pages/sec")
                        sys.stdout.flush()
                else:
                    skipped += 1
                    
            except requests.Timeout:
                failed += 1
            except requests.RequestException:
                failed += 1
            except Exception as e:
                failed += 1
        
        elapsed = time.time() - self.start_time
        print(f"[SitemapPageScraper] COMPLETE: {crawled} pages crawled, {failed} failed, {skipped} skipped in {elapsed:.0f}sec")
        sys.stdout.flush()
        
        return {
            'crawled': crawled,
            'failed': failed,
            'skipped': skipped,
            'total_urls_in_sitemap': len(sitemap_urls),
            'duration_seconds': elapsed
        }
    
    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract page title quickly."""
        h1 = soup.select_one('h1')
        if h1:
            return h1.get_text(strip=True)[:200]
        return 'Untitled'
    
    def _extract_content(self, soup: BeautifulSoup) -> str:
        """Extract main content as markdown."""
        # Try main content areas
        main = soup.select_one('main, article, .main-content, [role="main"]')
        if not main:
            main = soup.find('body')
        
        if not main:
            return ""
        
        # Quick clean
        for elem in main.find_all(['script', 'style', 'nav', 'footer', 'img']):
            elem.decompose()
        
        # Decode HTML entities first to avoid encoding issues
        content_str = str(main)
        content_str = html_module.unescape(content_str)
        
        # Convert with minimal processing
        h = HTML2Text()
        h.ignore_links = False
        h.ignore_images = True
        h.body_width = 0
        h.unicode_snob = True
        
        try:
            markdown = h.handle(content_str)
        except Exception as e:
            markdown = content_str
        
        # Quick cleanup
        lines = [line.rstrip() for line in markdown.split('\n') if line.strip()]
        return '\n'.join(lines[:500])
    
    def _save_page(self, url: str, page_data: Dict) -> Path:
        """Save page to file with a cleaner, less deep directory structure."""
        from urllib.parse import urlparse
        
        parsed = urlparse(url)
        # Filter out empty parts and common prefix 'borger' if it's too deep
        path_parts = [p for p in parsed.path.split('/') if p]
        
        if not path_parts:
            dir_path = self.pages_dir
            filename = "index.json"
        elif len(path_parts) == 1:
            dir_path = self.pages_dir
            filename = f"{path_parts[0]}.json"
        else:
            # We want to keep a structure but not too deep.
            # Example: /borger/personligt/flytning/indrejse-til-danmark/
            # Old: borger/personligt/flytning/indrejse-til-danmark/indrejse-til-danmark.json
            # New target: borger/flytning/indrejse-til-danmark.json
            
            main_category = path_parts[0] # e.g., 'borger'
            sub_category = path_parts[-2] # e.g., 'flytning'
            slug = path_parts[-1]         # e.g., 'indrejse-til-danmark'
            
            if len(path_parts) == 2:
                dir_path = self.pages_dir / main_category
            else:
                dir_path = self.pages_dir / main_category / sub_category
            
            filename = f"{slug}.json"

        # Create directory
        dir_path.mkdir(parents=True, exist_ok=True)
        filepath = dir_path / filename
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(page_data, f, ensure_ascii=False, indent=2)
        
        return filepath
