"""Scraper for general Randers.dk pages (not news articles)."""
import json
import requests
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Set
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import html2text
from html2text import HTML2Text

from backend.config import BASE_URL, DATA_DIR


class PageScraper:
    """Scraper for collecting all Randers.dk pages for indexing/search."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        # Use connection pooling for faster requests
        adapter = requests.adapters.HTTPAdapter(pool_connections=10, pool_maxsize=10)
        self.session.mount('https://', adapter)
        self.session.mount('http://', adapter)
        
        self.visited_urls: Set[str] = set()
        self.pages_dir = DATA_DIR.parent / "pages"
        self.pages_dir.mkdir(parents=True, exist_ok=True)
        self.start_time = time.time()
    
    def crawl_site(self, max_pages: int = 5000, start_url: str = None) -> Dict:
        """
        Crawl all pages on Randers.dk using BFS.
        
        Args:
            max_pages: Maximum number of pages to crawl
            start_url: URL to start crawling from (default: BASE_URL)
        
        Returns:
            Dictionary with crawl results
        """
        if start_url is None:
            start_url = BASE_URL
        
        print(f"[PageScraper] Starting crawl: max_pages={max_pages}")
        sys.stdout.flush()
        
        to_crawl = [start_url]
        crawled = 0
        failed = 0
        skipped = 0
        batch_size = 50  # Save every 50 pages
        
        while to_crawl and crawled < max_pages:
            url = to_crawl.pop(0)
            
            if url in self.visited_urls:
                skipped += 1
                continue
            
            self.visited_urls.add(url)
            
            # Skip if not Randers domain
            if not url.startswith(BASE_URL):
                skipped += 1
                continue
            
            # Skip news and problematic paths
            skip_patterns = ['/nyheder/', '/nyhedsarkiv/', '/search', '/api/', '/admin', '.pdf', '.docx']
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
                    
                    # Extract and queue links
                    new_urls = self._extract_links(soup, url)
                    for new_url in new_urls:
                        if new_url not in self.visited_urls:
                            to_crawl.append(new_url)
                    
                    # Progress output every batch
                    if crawled % batch_size == 0:
                        elapsed = time.time() - self.start_time
                        rate = crawled / elapsed if elapsed > 0 else 0
                        print(f"[PageScraper] Progress: {crawled}/{max_pages} pages | {rate:.1f} pages/sec")
                        sys.stdout.flush()
                else:
                    skipped += 1
                    
            except requests.Timeout:
                failed += 1
            except requests.RequestException:
                failed += 1
            except Exception:
                failed += 1
        
        elapsed = time.time() - self.start_time
        print(f"[PageScraper] COMPLETE: {crawled} pages crawled, {failed} failed, {skipped} skipped in {elapsed:.0f}sec")
        sys.stdout.flush()
        
        return {
            'crawled': crawled,
            'failed': failed,
            'skipped': skipped,
            'total_visited': len(self.visited_urls),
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
        import html as html_module
        content_str = str(main)
        content_str = html_module.unescape(content_str)
        
        # Convert with minimal processing
        h = HTML2Text()
        h.ignore_links = False
        h.ignore_images = True
        h.body_width = 0
        h.unicode_snob = True  # Better Unicode handling
        
        try:
            markdown = h.handle(content_str)
        except Exception as e:
            # Fallback if conversion fails
            markdown = content_str
        
        # Quick cleanup
        lines = [line.rstrip() for line in markdown.split('\n') if line.strip()]
        return '\n'.join(lines[:500])  # Limit to 500 lines
    
    def _extract_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        """Extract internal links (fast version)."""
        links = set()
        
        for link in soup.find_all('a', href=True, limit=100):  # Limit to 100 links per page
            href = link['href']
            if href.startswith('#') or href.startswith('javascript:'):
                continue
            
            absolute_url = urljoin(base_url, href)
            parsed = urlparse(absolute_url)
            clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
            
            if clean_url.startswith(BASE_URL):
                links.add(clean_url)
        
        return list(links)
    
    def _save_page(self, url: str, page_data: Dict) -> Path:
        """Save page to file with a cleaner, less deep directory structure."""
        from urllib.parse import urlparse
        
        parsed = urlparse(url)
        # Filter out empty parts
        path_parts = [p for p in parsed.path.split('/') if p]
        
        if not path_parts:
            dir_path = self.pages_dir
            filename = "index.json"
        elif len(path_parts) == 1:
            dir_path = self.pages_dir
            filename = f"{path_parts[0]}.json"
        else:
            # Keep main category and sub category, but remove redundant leaf folders
            main_category = path_parts[0] 
            sub_category = path_parts[-2] 
            slug = path_parts[-1]         
            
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

