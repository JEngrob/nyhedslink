"""Sitemap parser and news article scraper."""
import re
import json
import html
import requests
from datetime import datetime
from pathlib import Path
from typing import List, Tuple, Optional, Callable
from bs4 import BeautifulSoup
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import html2text

from backend.config import SITEMAP_URL, DATA_DIR
from backend.models import NewsArticle


class NewsScraper:
    """Scraper for Randers news articles."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
    
    def get_sitemap_urls(self, year: Optional[int] = None, limit: Optional[int] = None) -> List[Tuple[str, Optional[str]]]:
        """
        Fetch and parse sitemap.xml to extract news article URLs.
        Returns articles filtered by year (if specified) or the N most recent articles sorted by lastmod date.
        
        Args:
            year: Filter articles by year (e.g., 2025). If None, uses limit instead.
            limit: Maximum number of articles to return (only used if year is None, default: 100)
        
        Returns:
            List of tuples containing (url, lastmod) for each news article,
            sorted by lastmod date (newest first).
        """
        try:
            response = self.session.get(SITEMAP_URL, timeout=30)
            response.raise_for_status()
            
            # Parse XML
            root = ET.fromstring(response.content)
            
            # Sitemap namespace
            namespace = {'ns': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
            
            urls = []
            for url_elem in root.findall('ns:url', namespace):
                loc_elem = url_elem.find('ns:loc', namespace)
                lastmod_elem = url_elem.find('ns:lastmod', namespace)
                
                if loc_elem is not None:
                    url = loc_elem.text
                    lastmod = lastmod_elem.text if lastmod_elem is not None else None
                    
                    # Filter for news/article URLs from /nyheder/
                    if self._is_news_url(url):
                        # If year filter is specified, check if article is from that year
                        if year is not None:
                            if lastmod:
                                try:
                                    if 'T' in lastmod:
                                        date_obj = datetime.fromisoformat(lastmod.replace('Z', '+00:00'))
                                    else:
                                        date_obj = datetime.strptime(lastmod[:10], '%Y-%m-%d')
                                    if date_obj.year == year:
                                        urls.append((url, lastmod))
                                except:
                                    # If we can't parse date, skip it when filtering by year
                                    pass
                            else:
                                # No lastmod, skip when filtering by year
                                pass
                        else:
                            # No year filter, include all
                            urls.append((url, lastmod))
            
            # Sort by lastmod date (newest first)
            # Handle None lastmod by putting them last
            def sort_key(item):
                url, lastmod = item
                if lastmod is None:
                    return datetime.min
                try:
                    if 'T' in lastmod:
                        return datetime.fromisoformat(lastmod.replace('Z', '+00:00'))
                    else:
                        return datetime.strptime(lastmod[:10], '%Y-%m-%d')
                except:
                    return datetime.min
            
            urls.sort(key=sort_key, reverse=True)
            
            # Apply limit if specified and no year filter
            if year is None and limit is not None:
                return urls[:limit]
            
            return urls
            
        except Exception as e:
            raise Exception(f"Error fetching sitemap: {str(e)}")
    
    def _is_news_url(self, url: str) -> bool:
        """
        Check if URL is a news article from Randers.
        Accepts both /nyheder/ and /nyhedsarkiv/ paths.
        Only URLs starting with https://www.randers.dk/nyheder/ or https://www.randers.dk/nyhedsarkiv/ are considered.
        Excludes the main news overview pages.
        """
        # Must start with either nyheder or nyhedsarkiv
        if not (url.startswith('https://www.randers.dk/nyheder/') or 
                url.startswith('https://www.randers.dk/nyhedsarkiv/')):
            return False
        
        # Exclude the main overview pages
        if url in ['https://www.randers.dk/nyheder/', 
                   'https://www.randers.dk/nyheder',
                   'https://www.randers.dk/nyhedsarkiv/',
                   'https://www.randers.dk/nyhedsarkiv']:
            return False
        
        # Parse URL to check if there's content after /nyheder/ or /nyhedsarkiv/
        parsed = urlparse(url)
        path_parts = [p for p in parsed.path.split('/') if p]  # Filter out empty strings
        
        # Must have at least one path segment after 'nyheder' or 'nyhedsarkiv'
        # Valid: /nyheder/article-slug/ or /nyheder/category/article-slug/
        # Valid: /nyhedsarkiv/article-slug/
        # Invalid: /nyheder/ or /nyhedsarkiv/ (empty after)
        if len(path_parts) > 1 and path_parts[0] in ['nyheder', 'nyhedsarkiv']:
            return True
        
        return False
    
    def _get_sitemap_state_path(self) -> Path:
        """
        Return the path to the sitemap state file.
        
        Returns:
            Path to sitemap_state.json file
        """
        return DATA_DIR.parent / "sitemap_state.json"
    
    def _load_sitemap_state(self) -> dict:
        """
        Load the saved sitemap state from JSON file.
        
        Returns:
            Dictionary with 'last_updated' and 'urls' keys, or empty dict if file doesn't exist
        """
        state_path = self._get_sitemap_state_path()
        if not state_path.exists():
            return {}
        
        try:
            with open(state_path, 'r', encoding='utf-8') as f:
                state = json.load(f)
                return state
        except Exception as e:
            print(f"Warning: Could not load sitemap state: {e}")
            return {}
    
    def _save_sitemap_state(self, urls: List[Tuple[str, Optional[str]]]) -> None:
        """
        Save the current sitemap state to JSON file.
        
        Args:
            urls: List of tuples containing (url, lastmod) for all news URLs in sitemap
        """
        state_path = self._get_sitemap_state_path()
        
        # Convert list of tuples to dictionary
        urls_dict = {}
        for url, lastmod in urls:
            urls_dict[url] = lastmod
        
        state = {
            "last_updated": datetime.now().isoformat(),
            "urls": urls_dict
        }
        
        try:
            # Ensure parent directory exists
            state_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(state_path, 'w', encoding='utf-8') as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Warning: Could not save sitemap state: {e}")
    
    def _build_state_from_local_files(self) -> None:
        """
        Build sitemap state from existing local JSON files.
        This is used when sitemap_state.json doesn't exist but we already have scraped articles.
        """
        print("Building sitemap state from existing local files...")
        
        urls_dict = {}
        
        # Iterate through all year/month directories
        if DATA_DIR.exists():
            for year_dir in DATA_DIR.iterdir():
                if year_dir.is_dir() and year_dir.name.isdigit():
                    for month_dir in year_dir.iterdir():
                        if month_dir.is_dir():
                            for json_file in month_dir.glob("*.json"):
                                try:
                                    with open(json_file, 'r', encoding='utf-8') as f:
                                        article = json.load(f)
                                    url = article.get('url')
                                    lastmod = article.get('last_modified')
                                    if url:
                                        urls_dict[url] = lastmod
                                except Exception as e:
                                    print(f"Warning: Could not read {json_file}: {e}")
        
        if urls_dict:
            state = {
                "last_updated": datetime.now().isoformat(),
                "urls": urls_dict
            }
            
            state_path = self._get_sitemap_state_path()
            try:
                state_path.parent.mkdir(parents=True, exist_ok=True)
                with open(state_path, 'w', encoding='utf-8') as f:
                    json.dump(state, f, ensure_ascii=False, indent=2)
                print(f"Built sitemap state with {len(urls_dict)} URLs from local files")
            except Exception as e:
                print(f"Warning: Could not save sitemap state: {e}")
        else:
            print("No local files found to build state from")
    
    def get_new_or_updated_urls(self, year: Optional[int] = None) -> List[Tuple[str, Optional[str]]]:
        """
        Compare current sitemap with saved state and return only new or updated URLs.
        
        Args:
            year: Filter articles by year (e.g., 2025). If None, checks all years.
        
        Returns:
            List of tuples containing (url, lastmod) for new or updated news articles,
            sorted by lastmod date (newest first).
        """
        # Get all current URLs from sitemap
        current_urls = self.get_sitemap_urls(year=year)
        
        # Load saved state
        saved_state = self._load_sitemap_state()
        saved_urls = saved_state.get('urls', {})
        
        # If no saved state exists, try to build it from local files
        if not saved_urls:
            self._build_state_from_local_files()
            # Reload state after building
            saved_state = self._load_sitemap_state()
            saved_urls = saved_state.get('urls', {})
        
        # If still no saved state, return all URLs as new
        if not saved_urls:
            return current_urls
        
        # Find new or updated URLs
        new_or_updated = []
        
        for url, lastmod in current_urls:
            saved_lastmod = saved_urls.get(url)
            
            # If URL not in saved state, it's new
            if saved_lastmod is None:
                new_or_updated.append((url, lastmod))
                continue
            
            # If lastmod is None in current sitemap, treat as potentially updated
            if lastmod is None:
                new_or_updated.append((url, lastmod))
                continue
            
            # Compare lastmod dates
            try:
                # Parse current lastmod
                if 'T' in lastmod:
                    current_date = datetime.fromisoformat(lastmod.replace('Z', '+00:00'))
                else:
                    current_date = datetime.strptime(lastmod[:10], '%Y-%m-%d')
                
                # Parse saved lastmod
                if 'T' in saved_lastmod:
                    saved_date = datetime.fromisoformat(saved_lastmod.replace('Z', '+00:00'))
                else:
                    saved_date = datetime.strptime(saved_lastmod[:10], '%Y-%m-%d')
                
                # If current date is newer, it's updated
                if current_date > saved_date:
                    new_or_updated.append((url, lastmod))
            except Exception:
                # If we can't parse dates, treat as potentially updated
                new_or_updated.append((url, lastmod))
        
        # Sort by lastmod date (newest first)
        def sort_key(item):
            url, lastmod = item
            if lastmod is None:
                return datetime.min
            try:
                if 'T' in lastmod:
                    return datetime.fromisoformat(lastmod.replace('Z', '+00:00'))
                else:
                    return datetime.strptime(lastmod[:10], '%Y-%m-%d')
            except:
                return datetime.min
        
        new_or_updated.sort(key=sort_key, reverse=True)
        
        return new_or_updated
    
    def scrape_article(self, url: str, lastmod: Optional[str] = None) -> Optional[NewsArticle]:
        """
        Scrape a single article from the given URL.
        
        Args:
            url: The article URL to scrape
            lastmod: The last modified date from sitemap
            
        Returns:
            A NewsArticle object or None if scraping fails
        """
        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # CRITICAL: Extract ALL headings (h2 and h3) from the ORIGINAL HTML BEFORE any cleaning
            # This ensures we capture all headings even if they get removed later
            all_headings = []
            for hx in soup.find_all(['h2', 'h3']):
                hx_text = hx.get_text(strip=True)
                if hx_text and len(hx_text) > 3 and not ('seneste' in hx_text.lower() and 'nyt' in hx_text.lower()):
                    level = int(hx.name[1])  # Extract level from h2 -> 2, h3 -> 3
                    all_headings.append({
                        'text': hx_text,
                        'level': level
                    })
            
            # print(f"DEBUG: Found {len(all_headings)} headings (h2/h3) in original HTML")
            # for h in all_headings[:5]:
            #    print(f"  - {h['text'][:60]}")
            # print(f"DEBUG: all_headings content: {all_headings}")
            
            title = self._extract_title(soup)
            publication_date = self._extract_publication_date(soup)
            teaser = self._extract_teaser(soup)
            content = self._extract_content(soup, all_headings)  # Pass headings to content extraction
            
            # Validate that we got content
            if not content or len(content.strip()) < 50:
                print(f"Warning: No or insufficient content extracted from {url}")
                # Don't fail, but log a warning
            
            # Fix HTML entities in title and teaser
            title = self._fix_html_entities(title)
            if teaser:
                teaser = self._fix_html_entities(teaser)
            
            # Use lastmod from sitemap for tracking updates, but use publication_date for folder structure
            last_modified = lastmod or publication_date
            
            # Determine year and month from publication_date (for folder structure)
            # This ensures articles are sorted by when they were published, not when they were last modified
            date_str = publication_date or last_modified or datetime.now().isoformat()
            try:
                if 'T' in date_str:
                    date_obj = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                else:
                    date_obj = datetime.strptime(date_str[:10], '%Y-%m-%d')
                year = date_obj.year
                month = date_obj.month
            except:
                # Fallback to current date
                now = datetime.now()
                year = now.year
                month = now.month
            
            scraped_at = datetime.now().isoformat()
            
            return NewsArticle(
                url=url,
                title=title,
                publication_date=publication_date,
                teaser=teaser,
                content_markdown=content or "",  # Ensure we always have a string
                last_modified=last_modified,
                scraped_at=scraped_at,
                year=year,
                month=month
            )
            
        except Exception as e:
            print(f"Error scraping {url}: {str(e)}")
            import traceback
            traceback.print_exc()
            return None
    
    def _fix_html_entities(self, text: str) -> str:
        """Fix HTML entities like &oeslash; to proper Unicode characters."""
        if not text:
            return text
        try:
            # First replace non-standard HTML entities manually
            # &oeslash; and &Oeslash; are non-standard entities used by some CMS systems
            text = text.replace('&oeslash;', 'ø')
            text = text.replace('&Oeslash;', 'Ø')
            text = text.replace('&oslash;', 'ø')  # Alternative spelling
            text = text.replace('&Oslash;', 'Ø')   # Alternative spelling
            text = text.replace('&aelig;', 'æ')
            text = text.replace('&Aelig;', 'Æ')
            text = text.replace('&aring;', 'å')
            text = text.replace('&Aring;', 'Å')
            
            # Then use html.unescape for standard HTML entities
            decoded = html.unescape(text)
            
            # Also handle BeautifulSoup's get_text for nested HTML
            if '<' in decoded or '>' in decoded:
                decoded = BeautifulSoup(decoded, 'html.parser').get_text()
            return decoded
        except:
            return text
    
    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract article title."""
        # Try multiple selectors
        selectors = [
            'h1.article-title',
            'h1',
            'title',
            '.news-title',
            '.article-header h1',
        ]
        
        for selector in selectors:
            elem = soup.select_one(selector)
            if elem:
                title = elem.get_text(strip=True)
                if title:
                    # Remove site name if present
                    title = title.split('|')[0].split('-')[0].strip()
                    # Fix HTML entities
                    title = self._fix_html_entities(title)
                    return title
        
        return "Untitled"
    
    def _extract_publication_date(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract publication date from HTML.
        
        Priority order:
        1. <time> tag with specific classes from news template (text-body-sm-regular text-subtle)
        2. First <time> tag with datetime attribute
        3. Meta tag article:published_time
        4. Common date selectors
        
        Returns the datetime string in ISO format.
        """
        # 1. Try specific classes from the news template as seen in the screenshot
        # The class "text-body-sm-regular" and "text-subtle" are used for the date
        time_elem = soup.find('time', class_='text-body-sm-regular')
        if not time_elem:
            time_elem = soup.find('time', class_='text-subtle')
            
        if time_elem:
            datetime_attr = time_elem.get('datetime')
            if datetime_attr:
                return datetime_attr
            # Fallback to text if no datetime attribute
            text = time_elem.get_text(strip=True)
            if text:
                return text

        # 2. Try first <time> element with datetime attribute (generic)
        time_elem = soup.find('time', {'datetime': True})
        if time_elem:
            datetime_attr = time_elem.get('datetime')
            if datetime_attr:
                return datetime_attr
        
        # Try meta tags for published time
        meta_date = soup.find('meta', property='article:published_time')
        if meta_date and meta_date.get('content'):
            return meta_date['content']
        
        # Try all time elements
        for time_elem in soup.find_all('time'):
            datetime_attr = time_elem.get('datetime')
            if datetime_attr:
                return datetime_attr
            text = time_elem.get_text(strip=True)
            if text:
                return text
        
        # Try common date classes
        date_selectors = [
            '.article-date',
            '.published-date',
            '.date',
            '[class*="date"]',
        ]
        
        for selector in date_selectors:
            elem = soup.select_one(selector)
            if elem:
                text = elem.get_text(strip=True)
                if text:
                    return text
        
        return None
    
    def _extract_teaser(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract teaser/manchet text."""
        # Try meta description
        meta_desc = soup.find('meta', {'name': 'description'})
        if meta_desc and meta_desc.get('content'):
            teaser = meta_desc['content']
            return self._fix_html_entities(teaser)
        
        # Try common teaser classes
        teaser_selectors = [
            '.article-teaser',
            '.teaser',
            '.manchet',
            '.lead',
            '.excerpt',
            '.article-intro',
            'p.lead',
        ]
        
        for selector in teaser_selectors:
            elem = soup.select_one(selector)
            if elem:
                text = elem.get_text(strip=True)
                if text:
                    return self._fix_html_entities(text)
        
        # Try first paragraph
        first_p = soup.select_one('article p, .content p, .article-content p')
        if first_p:
            text = first_p.get_text(strip=True)
            if text and len(text) > 50:  # Only if it's substantial
                return self._fix_html_entities(text[:500])  # Limit length
        
        return None
    
    def _extract_content(self, soup: BeautifulSoup, predefined_headings: list = None) -> str:
        """Extract main article content as Markdown, excluding images and 'Seneste nyt' section.
        
        Args:
            soup: BeautifulSoup object of the page
            predefined_headings: Optional list of h2 headings extracted from original HTML
        
        Returns:
            Markdown content string
        """
        # Try common content containers
        content_selectors = [
            'article',
            '.article-content',
            '.content',
            '.news-content',
            '.post-content',
            'main article',
            '[class*="article-body"]',
            '[class*="content"]',
        ]
        
        for selector in content_selectors:
            elem = soup.select_one(selector)
            if elem:
                # Clone the element to avoid modifying the original soup
                elem = BeautifulSoup(str(elem), 'html.parser')
                
                # Remove unwanted elements first
                # Remove images
                for img in elem.find_all('img'):
                    img.decompose()
                
                # Remove script, style, nav, header, footer
                for unwanted in elem(['script', 'style', 'nav', 'header', 'footer']):
                    unwanted.decompose()
                
                # Remove "Seneste nyt" section aggressively
                # Method 1: Find and remove sections/divs containing "Seneste nyt" heading
                sections_to_remove = []
                for section in elem.find_all(['section', 'div', 'aside']):
                    # Look for h2 headings containing "Seneste nyt"
                    headings_in_section = section.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
                    for h in headings_in_section:
                        h_text = h.get_text(strip=True).lower()
                        if 'seneste' in h_text and 'nyt' in h_text:
                            sections_to_remove.append(section)
                            break
                
                # Remove identified sections
                for section in sections_to_remove:
                    section.decompose()
                
                # Method 2: Find remaining headings with "Seneste nyt" (after sections removed)
                # Only check headings that are still in the tree
                headings_to_remove = []
                for heading in elem.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
                    # Skip if already removed
                    try:
                        text = heading.get_text(strip=True).lower()
                    except:
                        continue
                    if 'seneste' in text and 'nyt' in text:
                        headings_to_remove.append(heading)
                
                # Remove headings and all following siblings until next h2 or end
                for heading in headings_to_remove:
                    # Skip if already removed
                    try:
                        parent = heading.parent
                    except:
                        continue
                    
                    # If parent is a section/div, check if we should remove the whole parent
                    if parent and parent.name in ['section', 'div', 'aside']:
                        try:
                            parent_text = parent.get_text(strip=True).lower()
                            # If parent contains "seneste nyt", remove entire parent
                            if 'seneste' in parent_text and 'nyt' in parent_text:
                                parent.decompose()
                                continue
                        except:
                            pass
                    
                    # Otherwise, remove heading and all following siblings until next major heading
                    current = heading
                    while current:
                        try:
                            next_sibling = current.next_sibling
                            # Stop if we hit another h1 or h2 heading (end of section)
                            if (next_sibling and 
                                hasattr(next_sibling, 'name') and 
                                next_sibling.name in ['h1', 'h2']):
                                break
                            current.decompose()
                            current = next_sibling
                        except:
                            break
                
                # Method 3: Remove news card lists that are "Seneste nyt" sections
                for news_list in elem.find_all(class_=re.compile(r'news-list|block-card-swiper|block-card', re.I)):
                    # Check if it contains date patterns indicating it's a news list
                    list_text = news_list.get_text(strip=True).lower()
                    if re.search(r'\d{2}\.\d{2}\.\d{4}', list_text):
                        news_list.decompose()
                
                # Method 4: Final pass - remove any remaining elements with "Seneste nyt"
                for tag in elem.find_all(['section', 'div', 'aside']):
                    tag_text = tag.get_text(strip=True).lower()
                    # Only remove if it's clearly the "Seneste nyt" section
                    # Check if it has "seneste nyt" AND contains date patterns like "01.11.2025" (typical for news list)
                    if 'seneste' in tag_text and 'nyt' in tag_text:
                        # Check for date pattern (DD.MM.YYYY) which indicates it's a news list
                        if re.search(r'\d{2}\.\d{2}\.\d{4}', tag_text):
                            tag.decompose()
                
                # Before converting, extract all headings and their surrounding content
                # This ensures headings are preserved even if html2text misses them
                headings_found = elem.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
                
                # Create a mapping of heading text to level for later reinsertion
                headings_data = []
                for heading in headings_found:
                    heading_text = heading.get_text(strip=True)
                    if heading_text and not ('seneste' in heading_text.lower() and 'nyt' in heading_text.lower()):
                        level = int(heading.name[1])
                        headings_data.append({
                            'text': heading_text,
                            'level': level
                        })
                
                # Fix HTML entities in the cleaned HTML
                html_str = str(elem)
                # Decode HTML entities properly - first decode the string itself
                html_str = html.unescape(html_str)
                # Then use BeautifulSoup to properly decode any remaining entities
                html_soup = BeautifulSoup(html_str, 'html.parser')
                # Get the decoded HTML string
                html_str = str(html_soup)
                
                if html_str and len(html_str) > 100:
                    # Convert to Markdown - pass predefined headings
                    markdown_content = self._html_to_markdown(html_str, predefined_headings)
                    return markdown_content
        
        # Fallback to body (but still remove unwanted content)
        body = soup.find('body')
        if body:
            body = BeautifulSoup(str(body), 'html.parser')
            for img in body.find_all('img'):
                img.decompose()
            for unwanted in body(['script', 'style', 'nav', 'header', 'footer']):
                unwanted.decompose()
            # Remove "Seneste nyt" from body too
            for section in body.find_all(['section', 'div', 'aside']):
                section_text = section.get_text(strip=True).lower()
                if 'seneste nyt' in section_text:
                    section.decompose()
            for heading in body.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
                text = heading.get_text(strip=True).lower()
                if 'seneste nyt' in text:
                    parent = heading.parent
                    if parent:
                        parent_text = parent.get_text(strip=True).lower()
                        if 'seneste nyt' in parent_text:
                            parent.decompose()
                    else:
                        current = heading
                        while current:
                            next_sibling = current.next_sibling
                            current.decompose()
                            current = next_sibling
                    break
            
            # Decode HTML entities
            body_html = str(body)
            body_html = html.unescape(body_html)
            html_soup = BeautifulSoup(body_html, 'html.parser')
            html_str = str(html_soup)
            markdown_content = self._html_to_markdown(html_str, predefined_headings) # Pass predefined headings here too
            return markdown_content
        
        return ""
    
    def _html_to_markdown(self, html_str: str, predefined_headings: list = None) -> str:
        """Convert HTML to clean Markdown with proper heading handling.
        
        Args:
            html_str: The HTML string to convert
            predefined_headings: Optional list of heading dicts with 'text' and 'level' keys
        """
        # Ensure HTML entities are decoded before conversion
        html_decoded = html.unescape(html_str)
        
        # Parse HTML to extract content and manually handle headings
        soup_for_markdown = BeautifulSoup(html_decoded, 'html.parser')
        
        # Use predefined headings if provided, otherwise find them
        headings_info = predefined_headings if predefined_headings else []
        
        # If no predefined headings, find them in the HTML
        if not headings_info:
            for heading in soup_for_markdown.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
                heading_text = heading.get_text(strip=True)
                # Skip empty headings or "Seneste nyt" headings
                if heading_text and not ('seneste' in heading_text.lower() and 'nyt' in heading_text.lower()):
                    level = int(heading.name[1])  # Extract number from h1, h2, etc.
                    headings_info.append({
                        'text': heading_text,
                        'level': level
                    })
        
        # if headings_info:
        #    print(f"Processing {len(headings_info)} headings")
        #    print(f"DEBUG: headings_info content: {headings_info}")
        
        # Convert HTML to markdown using html2text
        h = html2text.HTML2Text()
        h.ignore_links = False
        h.ignore_images = True  # Vi vil ikke have billeder
        h.body_width = 0  # Ingen line wrapping
        h.unicode_snob = True  # Bedre Unicode håndtering
        h.skip_internal_links = True
        h.escape_snob = False
        h.bypass_tables = False
        h.mark_code = False
        h.default_image_alt = ""
        
        markdown = h.handle(html_decoded)
        # CRITICAL: Manually rebuild markdown with headings
        # The issue is that html2text might not preserve all headings properly
        # So we extract headings from the original HTML and inject them into markdown
        
        markdown_lines = markdown.split('\n')
        result_lines = []
        
        if headings_info:
            # Build a mapping of heading text to their markdown representation
            heading_map = {}
            for heading_info in headings_info:
                text = heading_info['text']
                level = heading_info['level']
                heading_md = '#' * level + ' ' + text
                heading_map[text.lower()] = heading_md
            
            # Process markdown line by line, looking for heading content
            for line in markdown_lines:
                line_stripped = line.strip()
                line_lower = line_stripped.lower()
                
                # Normalize: remove any leading # and whitespace for comparison
                normalized = re.sub(r'^\s*#+\s*', '', line_stripped).lower()
                
                # Check if this line is a heading that should be converted
                found_heading = False
                for heading_text, heading_md in heading_map.items():
                    # Match if normalized line equals heading text (handles both plain text and already-markdowned headings)
                    if normalized == heading_text.lower():
                        result_lines.append(heading_md)
                        found_heading = True
                        break
                    # Also check exact match on the line (fallback)
                    if line_lower == heading_text.lower():
                        result_lines.append(heading_md)
                        found_heading = True
                        break
                
                if not found_heading:
                    result_lines.append(line)
        else:
            result_lines = markdown_lines
        
        markdown = '\n'.join(result_lines)
        
        # Now remove multiple blank lines but keep structure around headings
        lines = markdown.split('\n')
        cleaned = []
        prev_was_blank = False
        
        for line in lines:
            is_blank = not line.strip()
            is_heading = line.strip().startswith('#')
            
            # Keep one blank line but skip excessive blanks
            if is_blank:
                if not prev_was_blank:
                    cleaned.append(line)
                prev_was_blank = True
            else:
                # Add blank line before non-h1 headings if previous wasn't blank
                if is_heading and cleaned and not is_heading and not cleaned[-1].strip() == '':
                    if not cleaned[-1].strip().startswith('#'):
                        cleaned.append('')
                cleaned.append(line)
                prev_was_blank = False
        
        markdown = '\n'.join(cleaned)
        
        # Also decode any remaining entities in markdown
        markdown = html.unescape(markdown)
        return self._clean_markdown(markdown)
    
    def _clean_markdown(self, markdown: str) -> str:
        """Clean and normalize markdown content."""
        if not markdown:
            return ""
        
        lines = markdown.split('\n')
        cleaned = []
        
        for line in lines:
            # Remove excessive whitespace (but preserve heading markers #)
            line = line.rstrip()
            
            # Skip empty lines at the start
            if not cleaned and not line:
                continue
            
            # Skip "Seneste nyt" sections (but not if it's a heading)
            if 'seneste nyt' in line.lower() and not line.strip().startswith('#'):
                continue
            
            # Skip lines that look like navigation or metadata
            if re.match(r'^\s*[-*]\s*(Nyheder|Kontakt|Find os|Genveje)', line, re.I):
                continue
            
            # Preserve headings (lines starting with #)
            cleaned.append(line)
        
        # Remove multiple consecutive empty lines (but preserve single empty lines around headings)
        result = []
        prev_empty = False
        prev_was_heading = False
        
        for i, line in enumerate(cleaned):
            is_heading = line.strip().startswith('#')
            is_empty = not line
            
            if is_empty:
                # Only add empty line if previous line wasn't empty and wasn't a heading
                if not prev_empty and not prev_was_heading:
                    result.append('')
                prev_empty = True
                prev_was_heading = False
            else:
                # If this is a heading and previous wasn't empty, add a blank line before it
                if is_heading and not prev_empty and result:
                    result.append('')
                result.append(line)
                prev_empty = False
                prev_was_heading = is_heading
        
        # Remove trailing empty lines
        while result and not result[-1]:
            result.pop()
        
        return '\n'.join(result).strip()
    
    def save_article(self, article: NewsArticle) -> Path:
        """
        Save article as JSON file in year/month directory structure.
        
        Args:
            article: NewsArticle to save
            
        Returns:
            Path to saved file
        """
        # Create directory structure
        article_dir = DATA_DIR / str(article.year) / f"{article.month:02d}"
        article_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate filename from URL
        parsed_url = urlparse(article.url)
        path_parts = [p for p in parsed_url.path.split('/') if p]
        if path_parts:
            slug = path_parts[-1]
        else:
            # Fallback to sanitized title
            slug = re.sub(r'[^\w\-]', '-', article.title.lower())[:100]
        
        # Ensure slug is not too long and has proper extension
        slug = slug[:100] if len(slug) <= 100 else slug[:100]
        if not slug.endswith('.json'):
            filename = f"{slug}.json"
        else:
            filename = slug
        
        filepath = article_dir / filename
        
        # Save as JSON
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(article.model_dump(), f, ensure_ascii=False, indent=2)
        
        return filepath
    
    def scrape_all(self, clear_existing: bool = False, years: List[int] = None, progress_callback: Optional[Callable] = None) -> dict:
        """
        Scrape new or updated news articles from specified years from sitemap.
        Only scrapes articles that are new or have been updated since last scraping.
        Articles are sorted by lastmod date (newest first).
        
        Args:
            clear_existing: If True, delete all existing scraped articles before scraping new ones.
                            Default is False to preserve existing articles.
            years: List of years to scrape (e.g., [2024, 2025, 2026]). 
                   If None, scrape ALL years (no year filter).
        
        Returns:
            Dictionary with scraping results
        """
        # Clear existing scrapes if requested
        if clear_existing:
            print("Clearing existing scraped articles...")
            try:
                import shutil
                if DATA_DIR.exists():
                    shutil.rmtree(DATA_DIR)
                    DATA_DIR.mkdir(parents=True, exist_ok=True)
                # Also clear sitemap state when clearing existing
                state_path = self._get_sitemap_state_path()
                if state_path.exists():
                    state_path.unlink()
                print("Existing articles cleared.")
            except Exception as e:
                print(f"Warning: Could not clear existing articles: {e}")
        
        # Get new or updated URLs
        all_urls = []
        if years is None:
            # No year filter - get all new/updated URLs
            print("Checking sitemap for new/updated articles (all years)...")
            urls = self.get_new_or_updated_urls(year=None)
            print(f"Found {len(urls)} new/updated news URLs")
            all_urls = urls
        else:
            # Filter by specific years
            for year in years:
                print(f"Checking sitemap for new/updated articles from {year}...")
                urls = self.get_new_or_updated_urls(year=year)
                print(f"Found {len(urls)} new/updated news URLs from {year}")
                all_urls.extend(urls)
        
        print(f"\nTotal URLs to scrape: {len(all_urls)}")
        
        # Initialize progress callback with total count
        if progress_callback:
            progress_callback(0, len(all_urls), None, 0, 0, 0, 0)
        
        scraped = 0
        failed = 0
        skipped = 0
        updated = 0
        successfully_scraped_urls = []  # Track URLs that were successfully scraped
        
        # Load saved state to determine if URLs are new or updated
        saved_state = self._load_sitemap_state()
        saved_urls = saved_state.get('urls', {})
        
        for i, (url, lastmod) in enumerate(all_urls, 1):
            # Check if this is a new URL or an update (without making HTTP request)
            is_new = url not in saved_urls
            
            print(f"{'Scraping' if is_new else 'Updating'} {i}/{len(all_urls)}: {url}")
            
            # Update progress callback
            if progress_callback:
                progress_callback(i, len(all_urls), url, scraped, failed, skipped, updated)
            
            # Scrape the article
            article = self.scrape_article(url, lastmod)
            
            if not article:
                failed += 1
                print(f"  -> Failed to scrape")
                if progress_callback:
                    progress_callback(i, len(all_urls), url, scraped, failed, skipped, updated)
                continue
            
            # Save article
            self.save_article(article)
            successfully_scraped_urls.append((url, lastmod))  # Track successful scrape
            
            if is_new:
                scraped += 1
                print(f"  -> New article saved")
            else:
                updated += 1
                print(f"  -> Updated successfully")
            
            # Update progress after saving
            if progress_callback:
                progress_callback(i, len(all_urls), url, scraped, failed, skipped, updated)
        
        # After scraping, update sitemap state with successfully scraped URLs
        # Only add URLs that were actually scraped to avoid marking failed URLs as "done"
        print("\nUpdating sitemap state...")
        
        # Merge existing state with newly scraped URLs
        existing_state = self._load_sitemap_state()
        existing_urls = existing_state.get('urls', {})
        
        # Add successfully scraped URLs to state
        for url, lastmod in successfully_scraped_urls:
            existing_urls[url] = lastmod
        
        # Save merged state
        merged_urls = [(url, lastmod) for url, lastmod in existing_urls.items()]
        self._save_sitemap_state(merged_urls)
        print(f"Sitemap state updated with {len(merged_urls)} URLs ({len(successfully_scraped_urls)} new/updated)")
        
        # Final progress update
        if progress_callback:
            progress_callback(len(all_urls), len(all_urls), None, scraped, failed, skipped, updated)
        
        return {
            'total': len(all_urls),
            'scraped': scraped,
            'failed': failed,
            'skipped': skipped,
            'updated': updated
        }

