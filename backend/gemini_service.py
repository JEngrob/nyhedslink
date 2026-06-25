"""Gemini service for generating backlinks using local pages and Structured Outputs."""
import json
import re
import logging
import requests
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Set, Dict, Tuple
from urllib.parse import urlparse, parse_qs, unquote

from google import genai
from google.genai import types

from backend.config import GEMINI_API_KEY, GEMINI_MODEL, PROMPTS_DIR, DATA_DIR, PAGES_DIR
from backend.models import BacklinkSuggestion, BacklinkResult, BacklinkCandidate, ExternalBacklinkResult, NamedEntities, ArticleAnalysis
from backend.known_entities import get_known_entity_url, construct_likely_url

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Safe print function that handles Unicode on Windows
def safe_print(*args, **kwargs):
    """Print with Unicode error handling for Windows console."""
    import sys
    import os
    
    if "flush" not in kwargs:
        kwargs["flush"] = True
    
    # Try to set UTF-8 encoding for stdout on Windows
    if sys.platform == 'win32':
        try:
            # Set console code page to UTF-8 (65001)
            os.system('chcp 65001 >nul 2>&1')
            # Also try to reconfigure stdout if available
            if hasattr(sys.stdout, 'reconfigure'):
                sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    
    try:
        # Try normal print first
        print(*args, **kwargs)
    except (UnicodeEncodeError, UnicodeDecodeError):
        # Fallback: handle encoding issues gracefully
        safe_args = []
        for arg in args:
            if isinstance(arg, str):
                try:
                    # Try to ensure UTF-8 encoding
                    if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
                        # Encode to bytes and decode with UTF-8
                        arg_bytes = arg.encode('utf-8', errors='replace')
                        arg = arg_bytes.decode('utf-8', errors='replace')
                except Exception:
                    # Last resort: use current encoding with replace
                    try:
                        encoding = sys.stdout.encoding or 'utf-8'
                        arg = arg.encode(encoding, errors='replace').decode(encoding, errors='replace')
                    except Exception:
                        # Absolute last resort: remove non-ASCII
                        arg = ''.join(c if ord(c) < 128 else '?' for c in arg)
            safe_args.append(arg)
        try:
            print(*safe_args, **kwargs)
        except Exception:
            # If all else fails, write bytes directly
            try:
                output = ' '.join(str(a) for a in safe_args) + '\n'
                sys.stdout.buffer.write(output.encode('utf-8', errors='replace'))
                sys.stdout.flush()
            except Exception:
                pass


class GeminiBacklinkService:
    """Service for generating backlinks using local pages and Gemini Structured Outputs."""
    
    # Danish stop words to filter out when extracting keywords
    STOP_WORDS = {
        'og', 'i', 'paa', 'pa', 'til', 'er', 'det', 'en', 'de', 'af', 'for', 
        'med', 'som', 'at', 'der', 'kan', 'skal', 'har', 'vil', 'blev', 'den',
        'kommer', 'faar', 'far', 'giver', 'bliver', 'vaere', 'have', 'denne',
        'kunne', 'ville', 'skulle', 'naar', 'nar', 'hvis', 'eller', 'men',
        'fra', 'om', 'sig', 'efter', 'alle', 'over', 'under', 'mellem',
        'ogsaa', 'ogsa', 'andre', 'saadan', 'sadan', 'hele', 'nye', 'mere',
        'naar', 'nu', 'kun', 'baade', 'bade', 'samt', 'via', 'ved', 'hos'
    }
    
    def __init__(self):
        """Initialize Gemini client."""
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not found in environment variables")
        self.client = genai.Client(api_key=GEMINI_API_KEY)
        self.model = GEMINI_MODEL
        self._pages_cache: Optional[List[Dict]] = None
    
    def pre_analyze_article(self, article_title: str, article_content: str) -> ArticleAnalysis:
        """
        Brug Gemini til at analysere artikel INDEN kandidat-søgning.

        Dette giver bedre forståelse af artikel-type og emner, hvilket bruges til
        mere målrettet søgning i lokale sider.

        Args:
            article_title: Article title
            article_content: Article content

        Returns:
            ArticleAnalysis object
        """
        safe_print("\n[PRE-ANALYSIS] Analyzing article type and key topics...")

        prompt = f"""Analyser denne nyhedsartikel og identificer:

Titel: {article_title}
Indhold: {article_content[:1500]}

1. **article_type** (vælg én af disse):
   - "praktisk_service" (vand, renovation, trafik, kommunale services)
   - "event" (arrangementer, events, aktiviteter)
   - "politik" (byråd, politiske beslutninger, høringer)
   - "institution" (skole, børnehave, ældrecenter)
   - "velgoerenhed" (fundraising, sociale projekter, frivilligt arbejde)
   - "andet"

2. **key_topics** (3-5 vigtigste emner, specifikt):
   Eksempel: ["Royal Run 2026", "motionsløb", "DGI", "træningsarrangementer"]

3. **geographic_focus** (hvis relevant, ellers null):
   Eksempel: "Assentoft", "Nordby", "Hele Randers", eller null

4. **target_audience** (vælg én):
   - "alle_borgere"
   - "familier"
   - "idraetsinteresserede"
   - "erhvervsdrivende"
   - "andet"

Returner JSON med disse felter."""

        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ArticleAnalysis,
                    temperature=0.3
                )
            )

            # Parse JSON response
            analysis = ArticleAnalysis.model_validate_json(response.text)

            safe_print(f"[PRE-ANALYSIS] Article type: {analysis.article_type}")
            safe_print(f"[PRE-ANALYSIS] Key topics: {', '.join(analysis.key_topics)}")
            if analysis.geographic_focus:
                safe_print(f"[PRE-ANALYSIS] Geographic focus: {analysis.geographic_focus}")
            safe_print(f"[PRE-ANALYSIS] Target audience: {analysis.target_audience}")

            return analysis

        except Exception as e:
            logger.error(f"Error pre-analyzing article: {e}")
            safe_print(f"[PRE-ANALYSIS] Error: {e}")
            # Return default analysis on error
            return ArticleAnalysis(
                article_type="andet",
                key_topics=[],
                geographic_focus=None,
                target_audience="alle_borgere"
            )

    def _extract_keywords(self, title: str, content: str) -> List[str]:
        """
        Extract relevant keywords from article title and content.
        
        Args:
            title: Article title
            content: Article content
            
        Returns:
            List of unique keywords (most important first)
        """
        # Combine title (weighted more) and content
        text = (title + " " + title + " " + title + " " + content).lower()
        
        # Extract words (including Danish characters)
        words = re.findall(r'\b[a-zA-ZæøåÆØÅ]+\b', text)
        
        # Filter: remove stop words and short words
        keywords = [w for w in words if len(w) > 3 and w not in self.STOP_WORDS]
        
        # Count frequency and return unique, sorted by frequency
        word_freq = {}
        for w in keywords:
            word_freq[w] = word_freq.get(w, 0) + 1
        
        # Sort by frequency (most common first) and return unique
        sorted_keywords = sorted(word_freq.keys(), key=lambda x: word_freq[x], reverse=True)
        return sorted_keywords[:30]  # Top 30 keywords
    
    def _calculate_relevance(self, keywords: List[str], page_data: Dict) -> int:
        """
        Calculate relevance score for a page based on keyword matches.
        
        Args:
            keywords: List of keywords from article
            page_data: Page data dict with title and content_markdown
            
        Returns:
            Relevance score (higher = more relevant)
        """
        score = 0
        title = page_data.get("title", "").lower()
        content = page_data.get("content_markdown", "").lower()
        
        for kw in keywords:
            # Title matches are worth more
            if kw in title:
                score += 5
            # Content matches
            if kw in content:
                score += 1
        
        return score
    
    def _load_all_pages(self) -> List[Dict]:
        """
        Load all pages from data/pages/ directory.
        Uses caching to avoid re-reading files.
        
        Returns:
            List of page data dicts
        """
        if self._pages_cache is not None:
            return self._pages_cache
        
        pages = []
        
        if not PAGES_DIR.exists():
            logger.warning(f"Pages directory not found: {PAGES_DIR}")
            return pages
        
        # Recursively find all JSON files
        for json_file in PAGES_DIR.rglob("*.json"):
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    page_data = json.load(f)
                    # Ensure required fields exist
                    if "url" in page_data and "title" in page_data:
                        pages.append(page_data)
            except Exception as e:
                logger.debug(f"Error loading page {json_file}: {e}")
                continue
        
        self._pages_cache = pages
        logger.info(f"[PAGES] Loaded {len(pages)} pages from {PAGES_DIR}")
        return pages
    
    def search_local_pages(self, article_title: str, article_content: str, max_candidates: int = 15) -> List[Dict]:
        """
        Search local pages for relevant backlink candidates using pre-analysis.
        """
        safe_print("\n" + "╔" + "═" * 78 + "╗")
        safe_print(f"║ 🔍 TRIN 1: SØGER I LOKALE SIDER (data/pages/)".ljust(79) + "║")
        safe_print("╠" + "═" + "═" * 78 + "╣")
        safe_print(f"║ Artikel: {article_title[:68]}...".ljust(79) + "║")

        # Pre-analyze article to understand type and key topics
        analysis = self.pre_analyze_article(article_title, article_content)

        # Extract keywords - but enhance with key_topics from analysis
        keywords = self._extract_keywords(article_title, article_content)

        # Add key_topics from analysis to keywords (prioritize these)
        enhanced_keywords = []
        for topic in analysis.key_topics:
            # Split multi-word topics into keywords
            topic_words = [w.lower() for w in re.findall(r'\b[a-zA-ZæøåÆØÅ]+\b', topic)]
            for w in topic_words:
                if len(w) > 3 and w not in self.STOP_WORDS and w not in enhanced_keywords:
                    enhanced_keywords.append(w)

        # Add original keywords
        for kw in keywords:
            if kw not in enhanced_keywords:
                enhanced_keywords.append(kw)

        keywords = enhanced_keywords[:30]  # Top 30
        safe_print(f"║ Søgeord (enhanced): {', '.join(keywords[:8])}...".ljust(79) + "║")
        
        # Load all pages
        all_pages = self._load_all_pages()
        
        if not all_pages:
            safe_print("║ ⚠️  Ingen lokale sider fundet i data/pages/".ljust(79) + "║")
            safe_print("╚" + "═" * 78 + "╝")
            return []
        
        # Score each page
        scored_pages = []
        for page_data in all_pages:
            score = self._calculate_relevance(keywords, page_data)
            if score > 0:
                url = page_data["url"]

                # Boost score based on article type and URL path
                boost = 0
                if analysis.article_type == "velgoerenhed":
                    if "/sociale-forhold/" in url or "/frivillig" in url:
                        boost = 3
                elif analysis.article_type == "event":
                    if "/fritid/" in url or "/oplev/" in url or "/arrangementer" in url:
                        boost = 3
                elif analysis.article_type == "institution":
                    if "/institutioner/" in url or "/skole" in url or "/boernehave" in url:
                        boost = 3
                elif analysis.article_type == "politik":
                    if "/demokrati/" in url or "/byraad" in url or "/politik" in url:
                        boost = 3
                elif analysis.article_type == "praktisk_service":
                    if "/borger/" in url or "/service" in url:
                        boost = 2

                scored_pages.append({
                    "url": url,
                    "title": page_data["title"],
                    "content_preview": page_data.get("content_markdown", "")[:300],
                    "score": score + boost
                })

        # Sort by score (highest first) and take top candidates
        scored_pages.sort(key=lambda x: x["score"], reverse=True)
        candidates = scored_pages[:max_candidates]
        
        safe_print(f"║ Fundet: {len(scored_pages)} sider med match. Vælger de {len(candidates)} bedste.".ljust(79) + "║")
        if candidates:
            safe_print("╟" + "─" * 78 + "╢")
            for i, c in enumerate(candidates[:6], 1):
                safe_print(f"║ {i}. [{c['score']}] {c['title'][:65]}...".ljust(79) + "║")
        safe_print("╚" + "═" * 78 + "╝")
        
        return candidates
    
    def _verify_url(self, url: str, timeout: int = 5) -> Tuple[bool, str]:
        """
        Verify that a URL is accessible and follow redirects to get final URL.
        
        Args:
            url: URL to verify
            timeout: Timeout in seconds
            
        Returns:
            Tuple of (is_accessible, final_url)
        """
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        }
        try:
            # Use GET with a real browser User-Agent
            response = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True, stream=True)
            is_accessible = 200 <= response.status_code < 400
            
            # If we're still on a Google redirect domain, try to unwrap
            final_url = response.url
            if "grounding-api-redirect" in final_url:
                extracted = self._unwrap_google_redirect(final_url, response)
                if extracted and extracted != final_url:
                    try:
                        response2 = requests.get(
                            extracted, headers=headers, timeout=timeout, allow_redirects=True, stream=True
                        )
                        is_accessible = 200 <= response2.status_code < 400
                        final_url = response2.url
                    except Exception:
                        return False, extracted
                else:
                    return False, final_url
                
            return is_accessible, final_url
        except Exception as e:
            logger.debug(f"URL verification failed for {url}: {e}")
            return False, url

    def _unwrap_google_redirect(self, url: str, response: Optional[requests.Response] = None) -> str:
        """
        Try to extract the real target URL from Google's grounding redirect URLs.
        """
        try:
            # Prefer explicit Location header if present
            if response is not None:
                location = response.headers.get("Location")
                if location and location.startswith("http"):
                    return location
                # Check redirect history for a non-google location
                for hist in reversed(response.history or []):
                    hist_location = hist.headers.get("Location")
                    if hist_location and hist_location.startswith("http") and "google.com" not in hist_location:
                        return hist_location
            
            parsed = urlparse(url)
            query = parsed.query or ""
            params = dict((k, v[0]) for k, v in parse_qs(query).items() if v)
            
            # Common parameter names that may contain the real target URL
            for key in ("url", "q", "target", "u", "dest"):
                candidate = params.get(key)
                if candidate and candidate.startswith("http"):
                    return candidate
            
            # Fallback: search for a raw http(s) URL embedded in the string
            decoded = unquote(url)
            idx = decoded.find("http://")
            if idx == -1:
                idx = decoded.find("https://")
            if idx != -1:
                return decoded[idx:]
        except Exception:
            return url
        
        return url
    
    def _normalize_to_subsite_url(self, institution_name: str) -> str:
        """
        Konverter institution-navn til potentiel subsite URL.
        
        Eksempler:
        - "Vorup Børnehus" -> "vorupbornehus.randers.dk"
        - "Børnehuset Vorup" -> "vorupbornehus.randers.dk" (extract location name)
        - "Langå Skole" -> "langaaskole.randers.dk"
        - "Svalebo Ældrecenter" -> "svalebo.randers.dk"
        
        Args:
            institution_name: Institution name
            
        Returns:
            Potential subsite URL
        """
        normalized = institution_name.lower().strip()
        
        # Pattern: "Børnehuset X" or "X Børnehus" -> extract X and combine
        # Common patterns: "Børnehuset Vorup", "Vorup Børnehus", "Skolen i Langå"
        patterns = [
            (r'boernehuset\s+([a-zæøå]+)', 'bornehus'),  # "Børnehuset Vorup" -> "vorupbornehus"
            (r'([a-zæøå]+)\s+boernehus', 'bornehus'),     # "Vorup Børnehus" -> "vorupbornehus"
            (r'skolen\s+i\s+([a-zæøå]+)', 'skole'),       # "Skolen i Langå" -> "langaaskole"
            (r'([a-zæøå]+)\s+skole', 'skole'),            # "Langå Skole" -> "langaaskole"
            (r'([a-zæøå]+)\s+aeldrecenter', ''),          # "Svalebo Ældrecenter" -> "svalebo"
        ]
        
        location_name = None
        suffix = ''
        for pattern, suffix_to_add in patterns:
            match = re.search(pattern, normalized)
            if match:
                location_name = match.group(1)
                suffix = suffix_to_add
                normalized = location_name + suffix
                break
        
        # Replace Danish characters
        replacements = {
            'å': 'aa', 'æ': 'ae', 'ø': 'oe',
            ' ': '', '-': '', '.': '', ',': '',
            "'": '', '"': '', '!': '', '?': ''
        }
        for old, new in replacements.items():
            normalized = normalized.replace(old, new)
        
        # Remove any remaining non-alphanumeric characters
        normalized = re.sub(r'[^a-z0-9]', '', normalized)
        
        return f"https://{normalized}.randers.dk/"
    
    def extract_subsites_from_local_pages(self, local_candidates: List[Dict]) -> List[Dict]:
        """
        Extract subsite URLs from local pages' content_markdown.
        
        Mange lokale sider indeholder links til subsites, f.eks.:
        "Besøg Vorup Børnehus Link: https://vorupbornehus.randers.dk/..."
        
        Args:
            local_candidates: List of local page candidates
            
        Returns:
            List of subsite candidates with verified=True
        """
        subsites = []
        seen_urls = set()
        
        # Regex patterns for subsite URLs in markdown
        # Pattern 1: Markdown links [text](url) - extract URL from parentheses
        markdown_link_pattern = r'\[[^\]]+\]\((https?://[a-z0-9-]+\.randers\.dk[^\)]*)\)'
        # Pattern 2: Direct URLs (not in markdown links)
        direct_url_pattern = r'(?<!\]\()(https?://[a-z0-9-]+\.randers\.dk[^\s\)]*)'
        
        safe_print("\n[SUBSITE EXTRACTION] Parsing subsite URLs from local pages...")
        
        # Load all pages to get full content_markdown
        all_pages = self._load_all_pages()
        page_dict = {p["url"]: p for p in all_pages}
        
        for candidate in local_candidates:
            candidate_url = candidate["url"]
            
            # Get full page data
            if candidate_url not in page_dict:
                continue
            
            page_data = page_dict[candidate_url]
            content_markdown = page_data.get("content_markdown", "")
            
            # First, extract URLs from markdown links [text](url)
            markdown_matches = re.finditer(markdown_link_pattern, content_markdown, re.IGNORECASE)
            urls_found = []
            
            for match in markdown_matches:
                url = match.group(1)
                urls_found.append(url)
            
            # Then, find direct URLs (but skip if already found in markdown links)
            # Use negative lookbehind to avoid matching URLs inside markdown links
            direct_matches = re.finditer(direct_url_pattern, content_markdown, re.IGNORECASE)
            for match in direct_matches:
                url = match.group(1)
                # Only add if not already found
                if url not in urls_found:
                    urls_found.append(url)
            
            # Process all found URLs
            for full_url in urls_found:
                parsed = urlparse(full_url)
                domain = parsed.netloc.lower()
                
                # Filter: Only subsites (*.randers.dk but not www.randers.dk)
                if domain.endswith('.randers.dk') and domain != 'www.randers.dk' and domain != 'randers.dk':
                    # Normalize URL (remove trailing slash, etc.)
                    normalized_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"
                    
                    if normalized_url not in seen_urls:
                        seen_urls.add(normalized_url)
                        
                        # Verify URL
                        safe_print(f"[VERIFY] Checking subsite from local page: {normalized_url}...")
                        verified, final_url = self._verify_url(normalized_url)
                        
                        if verified:
                            safe_print(f"[VERIFY] OK - {final_url}")
                            # Higher score for subsites - they are very relevant when found
                            # Extract institution name from domain if possible
                            parsed_final = urlparse(final_url)
                            domain_name = parsed_final.netloc.replace('.randers.dk', '')
                            subsites.append({
                                "url": final_url,
                                "title": f"{domain_name.replace('-', ' ').title()} - Institutionens egen hjemmeside",
                                "content_preview": f"Institutionens officielle subsite. Fundet via: {candidate['title']}",
                                "score": 9,  # Very high score - subsites are highly relevant
                                "source": "local_page_link",
                                "verified": True
                            })
                        else:
                            safe_print(f"[VERIFY] FAILED - {normalized_url} (not accessible)")
        
        safe_print(f"[SUBSITE EXTRACTION] Found {len(subsites)} verified subsite(s) from local pages")
        return subsites
    
    def identify_institution_subsites(self, article_title: str, article_content: str) -> List[Dict]:
        """
        Identificer institution-navne i artiklen og konstruer potentielle subsite URLs.
        
        Institution-typer:
        - Børnehaver: "Vorup Børnehus" -> vorupbornehus.randers.dk
        - Skoler: "Langå Skole" -> langaaskole.randers.dk
        - Ældrecentre: "Svalebo Ældrecenter" -> svalebo.randers.dk
        - Kulturinst: "Randers Kunstmuseum" -> randerskunstmuseum.randers.dk
        
        Args:
            article_title: Article title
            article_content: Article content
            
        Returns:
            List of verified subsite candidates
        """
        safe_print("\n[INSTITUTION IDENTIFICATION] Identifying institution names...")
        
        # Use Gemini to identify institution names
        prompt = f"""Analyser denne nyhedsartikel og identificer alle institution-navne (skoler, børnehaver, ældrecentre, kulturinstitutioner, etc.).

Titel: {article_title}
Indhold: {article_content[:1000]}

Returner KUN institution-navne der sandsynligvis har et subsite på *.randers.dk.
Returner som JSON array med institution-navne, f.eks.:
["Vorup Børnehus", "Langå Skole"]

Hvis ingen institutioner findes, returner tom array []."""

        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.3
                )
            )
            
            # Parse JSON response
            try:
                institution_names = json.loads(response.text)
                if not isinstance(institution_names, list):
                    institution_names = []
            except:
                # Try to extract from text if not valid JSON
                institution_names = []
                # Simple fallback: look for common patterns
                text = article_title + " " + article_content
                patterns = [
                    r'([A-ZÆØÅ][a-zæøå]+(?:\s+[A-ZÆØÅ][a-zæøå]+)*)\s+(?:Børnehus|Skole|Ældrecenter|Kulturcenter|Museum)',
                    r'(?:Børnehuset|Skolens?|Ældrecentret)\s+([A-ZÆØÅ][a-zæøå]+)',
                ]
                for pattern in patterns:
                    matches = re.findall(pattern, text)
                    institution_names.extend(matches)
                institution_names = list(set(institution_names))[:5]  # Max 5
            
            safe_print(f"[INSTITUTION IDENTIFICATION] Found {len(institution_names)} institution(s): {institution_names}")
            
            # Construct and verify subsite URLs
            verified_subsites = []
            seen_urls = set()
            
            for institution_name in institution_names:
                if not institution_name or len(institution_name.strip()) < 3:
                    continue
                
                # Construct potential subsite URL
                potential_url = self._normalize_to_subsite_url(institution_name.strip())
                
                if potential_url not in seen_urls:
                    seen_urls.add(potential_url)
                    safe_print(f"[VERIFY] Checking constructed subsite: {potential_url} (from '{institution_name}')...")
                    
                    verified, final_url = self._verify_url(potential_url)
                    
                    if verified:
                        safe_print(f"[VERIFY] OK - {final_url}")
                        # Extract domain name for better title
                        parsed_final = urlparse(final_url)
                        domain_name = parsed_final.netloc.replace('.randers.dk', '').replace('-', ' ').title()
                        verified_subsites.append({
                            "url": final_url,
                            "title": f"{domain_name} - Institutionens egen hjemmeside",
                            "content_preview": f"Institutionens officielle subsite. Identificeret fra artikel: {institution_name}",
                            "score": 8,  # High score - constructed and verified
                            "source": "institution_name",
                            "verified": True
                        })
                    else:
                        safe_print(f"[VERIFY] FAILED - {potential_url} (not accessible)")
            
            safe_print(f"[INSTITUTION IDENTIFICATION] Verified {len(verified_subsites)} subsite(s) from institution names")
            return verified_subsites

        except Exception as e:
            logger.error(f"Error identifying institution subsites: {e}")
            safe_print(f"[INSTITUTION IDENTIFICATION] Error: {e}")
            return []

    def extract_named_entities(self, article_title: str, article_content: str) -> NamedEntities:
        """
        Identificer eksterne organisationer/virksomheder/events direkte nævnt i tekst.

        Args:
            article_title: Article title
            article_content: Article content

        Returns:
            NamedEntities object with identified entities
        """
        safe_print("\n[ENTITY EXTRACTION] Identifying external entities mentioned in article...")

        prompt = f"""Analyser denne nyhedsartikel og identificer EKSPLICIT NÆVNTE eksterne entiteter.

Titel: {article_title}
Indhold: {article_content}

REGLER:
- Kun entiteter der faktisk NÆVNES i teksten
- Ikke Randers Kommune eller kommunale afdelinger
- Returner tom liste hvis ingen eksterne entiteter nævnes

Identificer:
1. **organizations**: Eksterne organisationer (f.eks. "Danmarks Indsamling", "DGI", "Dansk Folkehjælp")
2. **companies**: Virksomheder (f.eks. "PostNord", "Lauritz.com", "DONG Energy")
3. **events**: Events/programmer (f.eks. "Royal Run", "Kulturnatten", "Folkemødet")
4. **authorities**: Myndigheder (f.eks. "Miljøstyrelsen", "Region Midtjylland", "Styrelsen for...")

Returner JSON med disse felter. Tomme lister hvor ingen findes."""

        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=NamedEntities,
                    temperature=0.2
                )
            )

            # Parse JSON response
            entities = NamedEntities.model_validate_json(response.text)

            total_entities = len(entities.organizations) + len(entities.companies) + len(entities.events) + len(entities.authorities)
            safe_print(f"[ENTITY EXTRACTION] Found {total_entities} entities:")
            if entities.organizations:
                safe_print(f"  - Organizations: {', '.join(entities.organizations)}")
            if entities.companies:
                safe_print(f"  - Companies: {', '.join(entities.companies)}")
            if entities.events:
                safe_print(f"  - Events: {', '.join(entities.events)}")
            if entities.authorities:
                safe_print(f"  - Authorities: {', '.join(entities.authorities)}")

            if total_entities == 0:
                safe_print("[ENTITY EXTRACTION] No external entities found in article")

            return entities

        except Exception as e:
            logger.error(f"Error extracting named entities: {e}")
            safe_print(f"[ENTITY EXTRACTION] Error: {e}")
            # Return empty entities on error
            return NamedEntities()

    def search_for_entity_websites(self, entities: NamedEntities) -> List[Dict]:
        """
        Søg efter officielle websites for identificerede entiteter.

        Strategy:
        1. Check known entities database first
        2. Ask Gemini to provide URL explicitly in text
        3. Try constructed .dk URLs as fallback

        Args:
            entities: NamedEntities object with identified entities

        Returns:
            List of candidate dicts with url, title, verified status
        """
        safe_print("\n[ENTITY WEBSITE SEARCH] Searching for official websites...")

        candidates = []
        seen_urls: Set[str] = set()

        # Combine all entities into a single list with their types
        entity_list = []
        for entity_type, entity_names in [
            ("organization", entities.organizations),
            ("company", entities.companies),
            ("event", entities.events),
            ("authority", entities.authorities)
        ]:
            for entity_name in entity_names:
                entity_list.append((entity_type, entity_name))

        if not entity_list:
            safe_print("[ENTITY WEBSITE SEARCH] No entities to search for")
            return []

        safe_print(f"[ENTITY WEBSITE SEARCH] Searching for {len(entity_list)} entities...")

        verified_count = 0
        skipped_count = 0
        
        for idx, (entity_type, entity_name) in enumerate(entity_list, 1):
            # Progress indicator
            if idx % 10 == 0 or idx == len(entity_list):
                safe_print(f"[PROGRESS] Processing entity {idx}/{len(entity_list)}... ({verified_count} verified, {skipped_count} skipped)")

            # STEP 1: Check known entities database
            known_url = get_known_entity_url(entity_name)
            if known_url:
                # Verify URL still works
                verified, final_url = self._verify_url(known_url, timeout=5)
                if verified and final_url not in seen_urls:
                    seen_urls.add(final_url)
                    verified_count += 1
                    safe_print(f"[ENTITY {idx}/{len(entity_list)}] ✓ {entity_name} → {final_url} (known entity)")
                    candidates.append({
                        "url": final_url,
                        "title": entity_name,
                        "content_preview": f"Officiel hjemmeside for {entity_name}. Entitet direkte nævnt i artikel.",
                        "score": 9,
                        "source": "known_entity",
                        "entity_type": entity_type,
                        "verified": True
                    })
                    continue  # Skip to next entity

            # STEP 2: Ask Gemini - with improved prompt to write URL explicitly
            search_instruction = f"""Find den OFFICIELLE hjemmeside for: {entity_name}

VIGTIGT:
- Søg efter organisationens/virksomhedens PRIMÆRE website
- Undgå sociale medier, Wikipedia, nyhedsartikler
- Skriv URL'en EKSPLICIT i dit svar (ikke kun grounding metadata)
- Format: "Den officielle hjemmeside er: https://example.dk"

Entitet: {entity_name}
Type: {entity_type}

Find og SKRIV det officielle website URL i dit svar."""

            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=search_instruction,
                    config=types.GenerateContentConfig(
                        tools=[types.Tool(google_search=types.GoogleSearch())],
                        temperature=0.1
                    )
                )

                if hasattr(response, 'candidates') and len(response.candidates) > 0:
                    candidate = response.candidates[0]
                    response_text = response.text if hasattr(response, 'text') else ""

                    # Extract URLs from text first (prioritize this)
                    urls_from_text = self._extract_urls_from_text(response_text)

                    # Also get from grounding metadata
                    urls_from_grounding = []
                    if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                        urls_from_grounding = self._extract_urls_from_grounding(candidate.grounding_metadata, "", verbose=False)

                    # Combine: text URLs first, then grounding
                    all_urls = urls_from_text + urls_from_grounding

                    # Try to verify URLs
                    found_url = None
                    for item in all_urls[:3]:  # Try top 3
                        url = item["url"]
                        parsed = urlparse(url)
                        domain = parsed.netloc.lower()

                        # Skip Randers Kommune domains
                        if domain.endswith('.randers.dk') or domain == 'randers.dk':
                            skipped_count += 1
                            continue

                        # Skip duplicates
                        if url in seen_urls:
                            continue

                        # Verify URL
                        verified, final_url = self._verify_url(url, timeout=5)

                        if verified:
                            parsed_final = urlparse(final_url)
                            domain_final = parsed_final.netloc.lower()

                            # Double-check not randers.dk
                            if domain_final.endswith('.randers.dk') or domain_final == 'randers.dk':
                                skipped_count += 1
                                continue

                            if final_url not in seen_urls:
                                seen_urls.add(final_url)
                                found_url = final_url
                                verified_count += 1
                                safe_print(f"[ENTITY {idx}/{len(entity_list)}] ✓ {entity_name} → {final_url} (Gemini search)")
                                candidates.append({
                                    "url": final_url,
                                    "title": entity_name,
                                    "content_preview": f"Officiel hjemmeside for {entity_name}. Entitet direkte nævnt i artikel.",
                                    "score": 9,
                                    "source": "entity_gemini_search",
                                    "entity_type": entity_type,
                                    "verified": True
                                })
                                break  # Found a working URL, move to next entity

            except Exception as e:
                # Only log errors that aren't rate limits (those are expected)
                if "429" not in str(e) and "RESOURCE_EXHAUSTED" not in str(e):
                    safe_print(f"[ENTITY {idx}/{len(entity_list)}] ⚠ {entity_name}: {str(e)[:80]}")

            # STEP 3: Fallback - construct likely URL
            if not found_url and entity_name not in [c["title"] for c in candidates]:
                constructed_url = construct_likely_url(entity_name)

                if constructed_url:
                    verified, final_url = self._verify_url(constructed_url, timeout=5)

                    if verified and final_url not in seen_urls:
                        parsed_final = urlparse(final_url)
                        domain_final = parsed_final.netloc.lower()

                        if not (domain_final.endswith('.randers.dk') or domain_final == 'randers.dk'):
                            seen_urls.add(final_url)
                            found_url = final_url
                            verified_count += 1
                            safe_print(f"[ENTITY {idx}/{len(entity_list)}] ✓ {entity_name} → {final_url} (constructed)")
                            candidates.append({
                                "url": final_url,
                                "title": entity_name,
                                "content_preview": f"Officiel hjemmeside for {entity_name}. Entitet direkte nævnt i artikel.",
                                "score": 8,  # Slightly lower score for constructed URLs
                                "source": "entity_constructed_url",
                                "entity_type": entity_type,
                                "verified": True
                            })

        safe_print(f"\n[ENTITY WEBSITE SEARCH] Total: {len(candidates)} verified entity website(s)")
        return candidates

    def _extract_urls_from_text(self, text: str) -> List[Dict]:
        """
        Extract URLs from plain text using regex.
        
        Args:
            text: Text to search for URLs
            
        Returns:
            List of dicts: {url, title, query}
        """
        urls: List[Dict] = []
        seen: Set[str] = set()
        
        # Regex for URLs
        url_pattern = r'https?://[^\s<>"\')\]]+[^\s<>"\')\].,]'
        
        for match in re.finditer(url_pattern, text):
            url = match.group(0)
            # Skip Google redirect URLs
            if 'google.com' in url or 'vertexaisearch' in url:
                continue
            if url in seen:
                continue
            seen.add(url)
            
            # Try to extract domain as title
            parsed = urlparse(url)
            domain = parsed.netloc
            
            urls.append({
                "url": url,
                "title": domain,
                "query": None
            })
        
        return urls
    
    def _extract_urls_from_grounding(self, grounding_metadata, response_text: str = None, verbose: bool = True) -> List[Dict]:
        """
        Extract URLs from Gemini's grounding metadata AND response text.
        
        Args:
            grounding_metadata: Grounding metadata from Gemini response
            response_text: Optional response text to also search for URLs
            
        Returns:
            List of dicts: {url, title, query}
        """
        urls: List[Dict] = []
        seen: Set[str] = set()
        
        try:
            # Extract search queries
            search_queries = []
            if hasattr(grounding_metadata, 'web_search_queries'):
                search_queries = list(grounding_metadata.web_search_queries) if grounding_metadata.web_search_queries else []
                if verbose and search_queries:
                    safe_print(f"[GROUNDING] Search queries: {', '.join(search_queries[:2])}{'...' if len(search_queries) > 2 else ''}")
            
            redirect_count = 0
            # Extract grounding chunks (URLs from Google Search)
            if hasattr(grounding_metadata, 'grounding_chunks'):
                grounding_chunks = list(grounding_metadata.grounding_chunks) if grounding_metadata.grounding_chunks else []
                
                for chunk in grounding_chunks:
                    try:
                        if hasattr(chunk, 'web') and hasattr(chunk.web, 'uri'):
                            uri = chunk.web.uri
                            if uri:
                                # Skip Google redirect URLs - they're not useful
                                if 'vertexaisearch.cloud.google.com' in uri or 'grounding-api-redirect' in uri:
                                    redirect_count += 1
                                    continue
                                    
                                if uri in seen:
                                    continue
                                seen.add(uri)
                                # Try to associate with a search query (use first one as fallback)
                                query = search_queries[0] if search_queries else None
                                title = getattr(chunk.web, 'title', None)
                                urls.append({
                                    "url": uri,
                                    "title": title,
                                    "query": query
                                })
                    except Exception as e:
                        logger.debug(f"Error extracting URL from chunk: {e}")
                        continue
            
            # Log redirect count summary instead of individual messages
            if redirect_count > 0 and verbose:
                safe_print(f"[GROUNDING] Skipped {redirect_count} Google redirect URL(s)")
            
            # Also extract URLs from response text if provided
            if response_text:
                text_urls = self._extract_urls_from_text(response_text)
                for item in text_urls:
                    if item["url"] not in seen:
                        seen.add(item["url"])
                        urls.append(item)
                        if verbose:
                            safe_print(f"[GROUNDING] Found URL in text: {item['url']}")
                        
        except Exception as e:
            logger.warning(f"Error extracting URLs from grounding metadata: {e}")
        
        return urls
    
    def search_subsites_with_google(self, keywords: List[str], max_results: int = 10) -> List[Dict]:
        """
        Search for subsites using Google Search Grounding with multiple queries.
        
        Args:
            keywords: List of keywords from article
            max_results: Maximum number of results to return
            
        Returns:
            List of candidate dicts with url, title (from URL), verified status
        """
        safe_print("\n[GOOGLE SEARCH] Searching for subsites on *.randers.dk with multiple queries...")
        
        # Build multiple search queries with different keyword combinations
        search_queries = []
        
        # Query 1: First 5 keywords
        if len(keywords) >= 3:
            search_queries.append(f"site:*.randers.dk {' '.join(keywords[:5])}")
        
        # Query 2: Keywords 3-8 (different slice)
        if len(keywords) >= 6:
            search_queries.append(f"site:*.randers.dk {' '.join(keywords[2:7])}")
        
        # Query 3: Just the top 3 most important keywords
        if len(keywords) >= 3:
            search_queries.append(f"site:*.randers.dk {' '.join(keywords[:3])}")
        
        # Fallback: at least one query
        if not search_queries and keywords:
            search_queries.append(f"site:*.randers.dk {' '.join(keywords[:5])}")
        
        safe_print(f"[GOOGLE SEARCH] Running {len(search_queries)} subsite searches:")
        for i, q in enumerate(search_queries, 1):
            safe_print(f"  {i}. {q}")
        
        candidates = []
        seen_urls: Set[str] = set()
        
        for query_idx, search_query in enumerate(search_queries, 1):
            safe_print(f"\n[SUBSITE SEARCH {query_idx}/{len(search_queries)}] {search_query}")
            
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=f"Find relevant pages on Randers Kommune subsites: {search_query}",
                    config=types.GenerateContentConfig(
                        tools=[types.Tool(google_search=types.GoogleSearch())],
                        temperature=0.3
                    )
                )
                
                if hasattr(response, 'candidates') and len(response.candidates) > 0:
                    candidate = response.candidates[0]
                    if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                        response_text = response.text if hasattr(response, 'text') else ""
                        urls = self._extract_urls_from_grounding(candidate.grounding_metadata, response_text)
                        
                        safe_print(f"[SUBSITE SEARCH {query_idx}] Found {len(urls)} URLs")
                        
                        for item in urls[:5]:  # Max 5 per query
                            url = item["url"]
                            parsed = urlparse(url)
                            domain = parsed.netloc.lower()
                            
                            # Skip duplicates
                            if url in seen_urls:
                                continue
                            
                            # Filter: Only subsites (*.randers.dk but not www.randers.dk)
                            if domain.endswith('.randers.dk') and domain != 'www.randers.dk' and domain != 'randers.dk':
                                verified, final_url = self._verify_url(url)
                                
                                if verified:
                                    parsed_final = urlparse(final_url)
                                    domain_final = parsed_final.netloc.lower()
                                    
                                    if domain_final.endswith('.randers.dk') and domain_final != 'www.randers.dk':
                                        if final_url not in seen_urls:
                                            seen_urls.add(final_url)
                                            safe_print(f"[SUBSITE SEARCH {query_idx}] ✓ {final_url}")
                                            candidates.append({
                                                "url": final_url,
                                                "title": f"Subsite: {domain_final}",
                                                "content_preview": f"Fundet via søgning: {search_query}",
                                                "score": 5,
                                                "source": "google_search",
                                                "verified": True
                                            })
                            else:
                                safe_print(f"[SUBSITE SEARCH {query_idx}] Skip (not subsite): {domain}")
            except Exception as e:
                safe_print(f"[SUBSITE SEARCH {query_idx}] Error: {e}")
                continue
        
        safe_print(f"\n[GOOGLE SEARCH] Total: {len(candidates)} verified subsite(s) from {len(search_queries)} searches")
        return candidates
    
    def load_prompt_template(self) -> str:
        """Load prompt template from markdown file."""
        prompt_file = PROMPTS_DIR / "backlink_generation.md"
        if not prompt_file.exists():
            raise FileNotFoundError(f"Prompt template not found: {prompt_file}")
        
        with open(prompt_file, 'r', encoding='utf-8') as f:
            return f.read()
    
    def generate_backlinks(self, article_title: str, article_teaser: str, article_content: str) -> List[BacklinkSuggestion]:
        """
        Generate backlinks for an article using hybrid approach:
        1. Local pages (guaranteed to work)
        2. Google Search for subsites (verified with HTTP check)
        
        This method:
        1. Searches local pages for relevant candidates
        2. Searches subsites with Google Search Grounding
        3. Combines and sends all candidates to Gemini for evaluation
        4. Returns up to 5 backlinks, sorted by relevance
        
        Args:
            article_title: Article title
            article_teaser: Article teaser
            article_content: Article content in markdown
            
        Returns:
            List of backlink suggestions (max 5, sorted by relevance)
        """
        try:
            safe_print("\n[BACKLINKS] Starter intern backlink-generering...")
            logger.info("[BACKLINKS] Starter intern backlink-generering...")
            # Step 1: Find candidate pages from local data
            local_candidates = self.search_local_pages(article_title, article_content)
            
            # Step 2: Extract subsites from local pages' content_markdown
            subsites_from_local = self.extract_subsites_from_local_pages(local_candidates)
            
            # Step 3: Identify institution names and construct subsite URLs
            subsites_from_institutions = self.identify_institution_subsites(article_title, article_content)
            
            # Step 4: Search for subsites with Google Search (fallback)
            keywords = self._extract_keywords(article_title, article_content)
            google_candidates = self.search_subsites_with_google(keywords, max_results=5)
            
            # Step 5: Combine all candidates (prioritize local subsites)
            all_candidates = local_candidates + subsites_from_local + subsites_from_institutions + google_candidates
            
            if not all_candidates:
                safe_print("[RESULT] No candidate pages found - returning empty list")
                safe_print("=" * 80 + "\n")
                return []
            
            safe_print(f"\n[COMBINED] Total candidates: {len(all_candidates)} ({len(local_candidates)} local + {len(subsites_from_local)} subsites from local pages + {len(subsites_from_institutions)} subsites from institutions + {len(google_candidates)} from Google Search)")
            
            # Log subsites found
            if subsites_from_local:
                safe_print("[SUBSITES] Subsites found from local pages:")
                for sub in subsites_from_local[:5]:
                    safe_print(f"  - {sub['url']}")
            
            safe_print("-" * 80)
            
            # Step 4: Prepare prompt for Gemini
            # Prioritize subsites by putting them first in the list
            # Sort: subsites first (by score), then local pages (by score)
            def sort_key(c):
                source = c.get("source", "local")
                score = c.get("score", 0)
                # Subsites get priority: if subsite, return (0, score), else (1, score)
                is_subsite = source in ["local_page_link", "institution_name"]
                return (0 if is_subsite else 1, score)
            
            sorted_candidates = sorted(all_candidates, key=sort_key, reverse=True)
            
            # Include ALL subsites, then top local pages
            subsites_list = [c for c in sorted_candidates if c.get("source") in ["local_page_link", "institution_name"]]
            local_list = [c for c in sorted_candidates if c.get("source") not in ["local_page_link", "institution_name"]]
            
            # Combine: all subsites + top local pages (max 20 total)
            max_local = max(0, 20 - len(subsites_list))
            final_candidates = subsites_list + local_list[:max_local]
            
            # Simplify candidates for the prompt (remove score, keep essentials)
            candidates_for_prompt = [
                {
                    "url": c["url"],
                    "title": c["title"],
                    "content_preview": c["content_preview"][:200],
                    "source": c.get("source", "local")
                }
                for c in final_candidates
            ]
            
            # Log what we're sending to Gemini
            subsite_count = len(subsites_list)
            safe_print(f"[GEMINI INPUT] Sending {len(candidates_for_prompt)} candidates ({subsite_count} subsites + {len(local_list[:max_local])} local pages)")
            if subsites_list:
                safe_print("[SUBSITES IN PROMPT]:")
                for sub in subsites_list[:10]:
                    safe_print(f"  - {sub['url']}")
            
            prompt = f"""Du er en SEO-strateg for Randers Kommune. Din opgave er at analysere sammenhængen mellem en nyhedsartikel og kandidat-sider, og vælge de mest relevante backlinks.

## NEGATIVE EKSEMPLER (UNDGÅ DISSE)

### ❌ DÅRLIGT Match:
- Artikel om velgørenhed → Link til "Styrelsesvedtægt" (score 2/10) - Kun keyword-match, ikke semantisk relevant
- Artikel om løbetræning → Link til "Svømmehallens åbningstider" (score 3/10) - Begge handler om motion, men ingen direkte relation

### ✅ GODT Match:
- Artikel om velgørenhed → Link til "Sociale projekter" (score 9/10) - Direkte semantisk relation
- Artikel om Royal Run → Link til "Royal Run Randers" (score 10/10) - Perfekt match

**HUSK**: Keyword-match alene er IKKE nok. Spørg: "Ville læseren NATURLIGT klikke?"

## NYHEDSARTIKEL
Titel: {article_title}
Teaser: {article_teaser or "(ingen teaser)"}

## KANDIDAT-SIDER FRA RANDERS.DK
Alle disse sider eksisterer og er verificerede:

{json.dumps(candidates_for_prompt, ensure_ascii=False, indent=2)}

## ANALYSÉR FØRST

1. **Semantisk Kerne**: Er nyheden en servicebesked, pædagogisk tilbud, politisk beslutning, eller lokalområde-info?
2. **Brugerens Næste Skridt**: Hvad vil læseren sandsynligvis gøre efter at have læst nyheden?

## VURDER LINKS UD FRA (prioriteret rækkefølge)

1. **Handlingsorienteret**: Kan brugeren gøre noget aktivt? (tilmelde sig, bestille, anmelde)
2. **Kontekstuel Baggrund**: Er der en "hub-side" der forklarer emnet generelt?
3. **Geografisk Relevans**: Berører indholdet samme lokalområde?
4. **Relateret Service**: Er der en relevant kommunal service?

## UDVÆLGELSESKRITERIER

- **SUBSITES**: Hvis der findes subsites (*.randers.dk) i kandidat-listen, SKAL disse prioriteres højest. Subsites er institutionernes egne hjemmesider og er meget relevante når artiklen handler om en specifik institution.
- **Autoritet**: Prioritér /borger/, /erhverv/, /demokrati/, /oplev/ over andre
- **Diversitet**: Forskellige typer links (fakta, handling, geografisk) frem for lignende sider
- **Brugerværdi**: Ville en borger naturligt klikke for at få svar på spørgsmål nyheden efterlader?

## OUTPUT (3-5 backlinks, sorteret efter relevans)

For hver valgt side:
- url: PRÆCIS URL fra kandidat-listen
- relevance_score: 1-10 (hvor naturligt føles det for en borger at klikke)
- anchor_text: Aktiv linktekst (5-15 ord) der beskriver hvad læseren finder
- description: Kort forklaring af relevansen (10-30 ord)

## SCORING GUIDE

- **9-10**: Perfekt match - brugeren vil næsten garanteret klikke
- **7-8**: God match - naturlig forlængelse af artiklen
- **5-6**: Svag match ❌ EKSKLUDER
- **1-4**: Irrelevant ❌ EKSKLUDER

**RETURNER KUN links med score 7+**. Returner tom liste hvis ingen links opfylder kriterierne.

## ANCHOR TEXT

Gode: "Læs mere om vandforsyning i dit område", "Tilmeld dig arrangementet", "Se byrådets beslutninger"
Undgå: "Klik her", "Læs mere", generiske tekster

## VIGTIGT

- Vælg KUN URLs fra kandidat-listen
- Returner mellem 3 og 5 links hvis de er relevante (score 7+)
- Returner færre kun hvis der ikke findes nok relevante
- Returner tom liste hvis ingen er tilstrækkeligt relevante
- Kvalitet over kvantitet"""

            safe_print("[GEMINI] Sending candidates to Gemini for evaluation...")
            
            # Step 3: Call Gemini with Structured Output
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=BacklinkResult,
                    temperature=0.3  # Lower temperature for more consistent output
                )
            )
            
            # Step 4: Parse response
            try:
                result = BacklinkResult.model_validate_json(response.text)
            except Exception as e:
                safe_print(f"[ERROR] Failed to parse Gemini response: {e}")
                safe_print(f"[DEBUG] Raw response: {response.text[:500]}")
                return []
            
            # Step 5: Validate and convert to BacklinkSuggestion
            # Create mapping of URLs to their source and verified status
            url_metadata = {c["url"]: {"source": c.get("source", "local"), "verified": c.get("verified", True)} for c in all_candidates}
            valid_urls = set(url_metadata.keys())
            
            validated_backlinks = []
            for bl in result.backlinks[:6]:  # Max 6
                # Verify URL is from our candidate list
                if bl.url not in valid_urls:
                    safe_print(f"[WARNING] Gemini suggested URL not in candidates: {bl.url}")
                    continue

                # Only accept relevance scores 7+ for internal links
                if bl.relevance_score < 7:
                    safe_print(f"[SKIP] Relevance score too low ({bl.relevance_score}/10): {bl.url}")
                    continue

                metadata = url_metadata[bl.url]
                validated_backlinks.append(BacklinkSuggestion(
                    url=bl.url,
                    description=bl.description,
                    anchor_text=bl.anchor_text,
                    relevance_score=bl.relevance_score,
                    grounded=True,
                    verified=metadata["verified"],
                    source=metadata["source"]
                ))
            
            # Sort by relevance score (already should be, but ensure)
            validated_backlinks.sort(key=lambda x: x.relevance_score, reverse=True)

            # Limit to max 5 internal links
            validated_backlinks = validated_backlinks[:5]

            # Final summary
            safe_print("\n[RESULT] " + "=" * 70)
            safe_print(f"[RESULT] Generated {len(validated_backlinks)} backlink(s)")
            if validated_backlinks:
                for i, bl in enumerate(validated_backlinks, 1):
                    source_label = f" [{bl.source}]" if bl.source == "google_search" else ""
                    safe_print(f"  {i}. (score={bl.relevance_score}){source_label} {bl.anchor_text[:40]}...")
                    safe_print(f"     URL: {bl.url}")
            safe_print("=" * 80 + "\n")
            
            return validated_backlinks
            
        except Exception as e:
            safe_print(f"\n[ERROR] Exception during backlink generation: {e}")
            logger.error(f"Error generating backlinks: {e}")
            raise
    
    def save_backlinks_to_article(self, year: int, month: int, filename: str, backlinks: List[BacklinkSuggestion]) -> None:
        """
        Save backlinks to article JSON file.
        
        Args:
            year: Article year
            month: Article month
            filename: Article filename
            backlinks: List of backlink suggestions
        """
        filepath = DATA_DIR / str(year) / f"{month:02d}" / filename
        
        if not filepath.exists():
            raise FileNotFoundError(f"Article file not found: {filepath}")
        
        # Read existing article data
        with open(filepath, 'r', encoding='utf-8') as f:
            article_data = json.load(f)
        
        # Update with backlinks
        article_data["backlinks"] = [bl.model_dump() for bl in backlinks]
        article_data["backlinks_generated_at"] = datetime.now().isoformat()
        article_data["backlinks_provider"] = "gemini-local"
        
        # Write back to file
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(article_data, f, ensure_ascii=False, indent=2)
    
    def search_external_links_with_google(self, article_title: str, article_content: str, max_results: int = 15) -> List[Dict]:
        """
        Search for external links using Google Search Grounding.
        
        Args:
            article_title: Article title
            article_content: Article content
            max_results: Maximum number of results to return
            
        Returns:
            List of candidate dicts with url, title, content_preview, verified status
        """
        safe_print("\n[EXTERNAL GOOGLE SEARCH] Asking Gemini to generate multiple search queries...")
        
        # Ask Gemini to generate MULTIPLE search queries for different angles
        query_prompt = f"""Analysér denne nyhedsartikel og generer 3-4 FORSKELLIGE Google-søgestrenge.

Hver søgestreng skal finde forskellige typer eksterne kilder:
1. OFFICIEL KILDE: Søg efter den primære organisation/begivenhed/initiativ nævnt i artiklen
2. FAGLIG KILDE: Søg efter styrelser, myndigheder eller faglige organisationer relateret til emnet
3. TEMA-SØGNING: Søg bredt på det overordnede emne/tema
4. (valgfri) SPECIFIK SØGNING: Hvis der nævnes specifikke programmer, events eller initiativer

REGLER:
- Fokuser på EMNER og ORGANISATIONER, IKKE personnavne
- Hver søgestreng skal være kort (3-6 ord)
- TILFØJ IKKE '-site:randers.dk' - det tilføjes automatisk
- Returner søgestrengene på separate linjer, én per linje

EKSEMPLER (for en artikel om Royal Run træning):
"Royal Run" officiel
motionsløb Danmark 2026
DGI løbetræning
Træn Med arrangement

Titel: {article_title}

Indhold (uddrag):
{article_content[:1500]}

Returner 3-4 søgestrenge, én per linje:"""
        
        try:
            query_response = self.client.models.generate_content(
                model=self.model,
                contents=query_prompt,
                config=types.GenerateContentConfig(temperature=0.3)
            )
            
            # Parse multiple search queries from response
            raw_queries = query_response.text.strip().split('\n')
            search_queries = []
            for q in raw_queries:
                q = q.strip().strip('"').strip("'").strip('-').strip('•').strip('*').strip()
                if q and len(q) > 3 and not q.startswith('#'):
                    # Remove numbering like "1." or "1)"
                    q = re.sub(r'^\d+[\.\)]\s*', '', q)
                    search_queries.append(q)
            
            # Limit to 4 queries max
            search_queries = search_queries[:4]
            
            safe_print(f"[EXTERNAL GOOGLE SEARCH] Generated {len(search_queries)} search queries:")
            for i, q in enumerate(search_queries, 1):
                safe_print(f"  {i}. {q}")
            
            # Run searches for EACH query and collect all candidates
            candidates = []
            seen_urls: Set[str] = set()
            
            for query_idx, search_query in enumerate(search_queries, 1):
                # Add site filter
                full_query = f"{search_query} -site:randers.dk"
                
                safe_print(f"\n[SEARCH {query_idx}/{len(search_queries)}] Searching: {full_query}")

                search_instruction = f"""Søg efter officielle kilder og hjemmesider relateret til: {full_query}

VIGTIGT: SKRIV URL'erne EKSPLICIT i dit svar!

Format: "Den officielle hjemmeside er: https://example.dk"

Find og list de mest relevante resultater. Prioriter:
1. Officielle organisationshjemmesider (fx royalrun.dk, dgi.dk)
2. Statslige styrelser og myndigheder (fx ens.dk, sst.dk)
3. Landsdækkende foreninger og initiativer
4. Nyhedsartikler fra store medier

Undgå lokale kommunesider.

SKRIV URL'erne direkte i dit svar så de kan ekstraheres."""
                
                try:
                    response = self.client.models.generate_content(
                        model=self.model,
                        contents=search_instruction,
                        config=types.GenerateContentConfig(
                            tools=[types.Tool(google_search=types.GoogleSearch())],
                            temperature=0.3
                        )
                    )
                    
                    if hasattr(response, 'candidates') and len(response.candidates) > 0:
                        candidate = response.candidates[0]
                        response_text = response.text if hasattr(response, 'text') else ""
                        safe_print(f"[SEARCH {query_idx}] Response: {response_text[:200]}...")

                        # Extract URLs from text first (prioritize this)
                        urls_from_text = self._extract_urls_from_text(response_text)

                        # Also get from grounding metadata if available
                        urls_from_grounding = []
                        if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                            urls_from_grounding = self._extract_urls_from_grounding(candidate.grounding_metadata, "")

                        # Combine: text URLs first, then grounding
                        urls = urls_from_text + urls_from_grounding

                        safe_print(f"[SEARCH {query_idx}] Found {len(urls)} URLs ({len(urls_from_text)} from text, {len(urls_from_grounding)} from grounding)")

                        for item in urls[:5]:  # Max 5 per query
                            url = item["url"]
                            title = item.get("title") or ""
                            parsed = urlparse(url)
                            domain = parsed.netloc.lower()

                            # Skip duplicates
                            if url in seen_urls:
                                continue
                                
                                # Filter: Exclude randers.dk
                                if domain.endswith('.randers.dk') or domain == 'randers.dk':
                                    continue
                                
                                # Skip very short domains
                                if len(domain) < 5:
                                    continue
                                
                                safe_print(f"[SEARCH {query_idx}] Checking: {url[:60]}...")
                                verified, final_url = self._verify_url(url, timeout=3)
                                
                                if verified:
                                    parsed_final = urlparse(final_url)
                                    domain_final = parsed_final.netloc.lower()
                                    
                                    if domain_final.endswith('.randers.dk') or domain_final == 'randers.dk':
                                        continue
                                    
                                    if final_url in seen_urls:
                                        continue
                                    seen_urls.add(final_url)
                                    
                                    safe_print(f"[SEARCH {query_idx}] ✓ OK: {final_url}")
                                    candidates.append({
                                        "url": final_url,
                                        "title": title or domain_final,
                                        "content_preview": f"Fundet via søgning: {search_query}",
                                        "score": 5,
                                        "source": "external_google_search",
                                        "verified": True
                                    })
                                else:
                                    safe_print(f"[SEARCH {query_idx}] ✗ FAILED: {url[:50]}...")
                except Exception as search_error:
                    safe_print(f"[SEARCH {query_idx}] Error: {search_error}")
                    continue
            
            safe_print(f"\n[EXTERNAL GOOGLE SEARCH] Total: {len(candidates)} verified external link(s) from {len(search_queries)} searches")
            
            # FALLBACK: If no candidates found, try a simpler title-based search
            if not candidates:
                safe_print("[EXTERNAL GOOGLE SEARCH] No results - trying fallback search based on title...")
                
                # Extract key terms from title (remove common words)
                title_words = [w for w in article_title.split() if len(w) > 3]
                fallback_query = " ".join(title_words[:4]) + " -site:randers.dk"
                safe_print(f"[EXTERNAL GOOGLE SEARCH] Fallback query: {fallback_query}")
                
                fallback_response = self.client.models.generate_content(
                    model=self.model,
                    contents=f"Find officielle hjemmesider og kilder om: {fallback_query}\n\nVIGTIGT: SKRIV URL'erne EKSPLICIT i dit svar (format: https://example.dk)",
                    config=types.GenerateContentConfig(
                        tools=[types.Tool(google_search=types.GoogleSearch())],
                        temperature=0.3
                    )
                )
                
                if hasattr(fallback_response, 'candidates') and len(fallback_response.candidates) > 0:
                    fallback_candidate = fallback_response.candidates[0]
                    fallback_text = fallback_response.text if hasattr(fallback_response, 'text') else ""

                    # Extract URLs from text first
                    fallback_urls_text = self._extract_urls_from_text(fallback_text)

                    # Also get from grounding metadata
                    fallback_urls_grounding = []
                    if hasattr(fallback_candidate, 'grounding_metadata') and fallback_candidate.grounding_metadata:
                        fallback_urls_grounding = self._extract_urls_from_grounding(fallback_candidate.grounding_metadata, "")

                    # Combine
                    fallback_urls = fallback_urls_text + fallback_urls_grounding
                    safe_print(f"[EXTERNAL GOOGLE SEARCH] Fallback found {len(fallback_urls)} URLs ({len(fallback_urls_text)} from text, {len(fallback_urls_grounding)} from grounding)")

                    for item in fallback_urls[:max_results]:
                        url = item["url"]
                        title = item.get("title") or ""
                        parsed = urlparse(url)
                        domain = parsed.netloc.lower()

                        if domain.endswith('.randers.dk') or domain == 'randers.dk':
                            continue
                        if len(domain) < 5:
                            continue

                        safe_print(f"[FALLBACK] Checking: {url}")
                        verified, final_url = self._verify_url(url, timeout=3)

                        if verified:
                            parsed_final = urlparse(final_url)
                            domain_final = parsed_final.netloc.lower()

                            if domain_final.endswith('.randers.dk') or domain_final == 'randers.dk':
                                continue

                            safe_print(f"[FALLBACK] OK - {final_url}")
                            candidates.append({
                                "url": final_url,
                                "title": title or domain_final,
                                "content_preview": f"Ekstern kilde fundet via fallback-søgning",
                                "score": 5,
                                "source": "external_google_search",
                                "verified": True
                            })

                    safe_print(f"[EXTERNAL GOOGLE SEARCH] After fallback: {len(candidates)} candidate(s)")
            
            return candidates
            
        except Exception as e:
            logger.error(f"Error searching external links with Google: {e}")
            safe_print(f"[EXTERNAL GOOGLE SEARCH] Error: {e}")
            return []
    
    def generate_external_backlinks(self, article_title: str, article_teaser: str, article_content: str) -> List[BacklinkSuggestion]:
        """
        Generate external backlinks for an article using entity extraction + Google Search.

        This method:
        1. Extracts named entities (organizations, companies, events) from article
        2. Searches for official websites for these entities (targeted search)
        3. Falls back to general Google Search if no entities found
        4. Verifies all URLs with HTTP check
        5. Sends candidates to Gemini for evaluation with high relevance requirements
        6. Returns 0-3 backlinks, sorted by relevance (only very relevant ones)

        Args:
            article_title: Article title
            article_teaser: Article teaser
            article_content: Article content in markdown

        Returns:
            List of external backlink suggestions (max 3, sorted by relevance)
        """
        try:
            safe_print("\n[EXTERNAL BACKLINKS] Starter ekstern backlink-generering...")
            logger.info("[EXTERNAL BACKLINKS] Starter ekstern backlink-generering...")

            # Step 1: Extract named entities from article
            entities = self.extract_named_entities(article_title, article_content)

            # Step 2: Search for entity websites (targeted search)
            entity_candidates = self.search_for_entity_websites(entities)

            # Step 3: If we found entity-based candidates, prioritize them
            # Otherwise, fall back to general Google Search
            external_candidates = []

            if entity_candidates:
                safe_print(f"[EXTERNAL BACKLINKS] Found {len(entity_candidates)} entity-based candidates - prioritizing these")
                external_candidates = entity_candidates

                # Optionally add a few more from general search (but prioritize entity-based)
                safe_print("[EXTERNAL BACKLINKS] Adding supplementary candidates from general search...")
                general_candidates = self.search_external_links_with_google(article_title, article_content, max_results=5)

                # Merge, avoiding duplicates
                seen_urls = {c["url"] for c in external_candidates}
                for gc in general_candidates:
                    if gc["url"] not in seen_urls:
                        external_candidates.append(gc)
                        seen_urls.add(gc["url"])
            else:
                safe_print("[EXTERNAL BACKLINKS] No entities found - using general Google Search")
                external_candidates = self.search_external_links_with_google(article_title, article_content, max_results=15)
            
            if not external_candidates:
                safe_print("[EXTERNAL BACKLINKS] No external candidate links found - returning empty list")
                safe_print("=" * 80 + "\n")
                return []
            
            safe_print(f"\n[EXTERNAL BACKLINKS] Found {len(external_candidates)} candidate(s)")
            safe_print("-" * 80)
            
            # Step 3: Prepare prompt for Gemini (with high relevance requirements)
            candidates_for_prompt = [
                {
                    "url": c["url"],
                    "domain": urlparse(c["url"]).netloc,
                    "content_preview": c["content_preview"][:200],
                    "source": c.get("source", "external")
                }
                for c in external_candidates[:15]  # Limit to top 15
            ]
            
            # Load external backlink prompt
            prompt_file = PROMPTS_DIR / "external_backlink_generation.md"
            if not prompt_file.exists():
                raise FileNotFoundError(f"External backlink prompt not found: {prompt_file}")
            
            with open(prompt_file, 'r', encoding='utf-8') as f:
                prompt_instructions = f.read()
            
            prompt = f"""{prompt_instructions}

## NYHEDSARTIKEL

Titel: {article_title}
Teaser: {article_teaser or "(ingen teaser)"}

## KANDIDAT-LINKS (eksterne kilder)

{json.dumps(candidates_for_prompt, ensure_ascii=False, indent=2)}

Analyser disse kandidater og vælg kun dem der har relevans til nyheden (score 5+).
Hvis ingen kandidater er tilstrækkeligt relevante, returner tom liste.
Returner maksimalt 5 eksterne backlinks, sorteret efter relevans."""

            safe_print("[GEMINI] Sending external candidates to Gemini for evaluation...")
            
            # Step 4: Call Gemini with Structured Output
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ExternalBacklinkResult,
                    temperature=0.3
                )
            )
            
            # Step 5: Parse response
            try:
                result = ExternalBacklinkResult.model_validate_json(response.text)
            except Exception as e:
                safe_print(f"[ERROR] Failed to parse Gemini response: {e}")
                safe_print(f"[DEBUG] Raw response: {response.text[:500]}")
                return []
            
            # Step 6: Validate and convert to BacklinkSuggestion
            url_metadata = {c["url"]: {"source": c.get("source", "external"), "verified": c.get("verified", True)} for c in external_candidates}
            valid_urls = set(url_metadata.keys())
            
            validated_backlinks = []
            for bl in result.external_backlinks[:5]:  # Max 5 from Gemini
                # Verify URL is from our candidate list
                if bl.url not in valid_urls:
                    safe_print(f"[WARNING] Gemini suggested URL not in candidates: {bl.url}")
                    continue

                # Only accept relevance scores 8+ for external links (very high bar)
                if bl.relevance_score < 8:
                    safe_print(f"[SKIP] Relevance score too low ({bl.relevance_score}/10): {bl.url}")
                    continue

                metadata = url_metadata[bl.url]
                validated_backlinks.append(BacklinkSuggestion(
                    url=bl.url,
                    description=bl.description,
                    anchor_text=bl.anchor_text,
                    relevance_score=bl.relevance_score,
                    grounded=True,
                    verified=metadata["verified"],
                    source=metadata["source"]
                ))

            # Sort by relevance score
            validated_backlinks.sort(key=lambda x: x.relevance_score, reverse=True)

            # Limit to max 3 external links (only the very best)
            validated_backlinks = validated_backlinks[:3]
            
            # Final summary
            safe_print("\n[EXTERNAL RESULT] " + "=" * 70)
            safe_print(f"[EXTERNAL RESULT] Generated {len(validated_backlinks)} external backlink(s)")
            if validated_backlinks:
                for i, bl in enumerate(validated_backlinks, 1):
                    safe_print(f"  {i}. (score={bl.relevance_score}) {bl.anchor_text[:40]}...")
                    safe_print(f"     URL: {bl.url}")
            safe_print("=" * 80 + "\n")
            
            return validated_backlinks
            
        except Exception as e:
            safe_print(f"\n[ERROR] Exception during external backlink generation: {e}")
            logger.error(f"Error generating external backlinks: {e}")
            raise
    
    def save_external_backlinks_to_article(self, year: int, month: int, filename: str, external_backlinks: List[BacklinkSuggestion]) -> None:
        """
        Save external backlinks to article JSON file.

        Args:
            year: Article year
            month: Article month
            filename: Article filename
            external_backlinks: List of external backlink suggestions
        """
        filepath = DATA_DIR / str(year) / f"{month:02d}" / filename

        if not filepath.exists():
            raise FileNotFoundError(f"Article file not found: {filepath}")

        # Read existing article data
        with open(filepath, 'r', encoding='utf-8') as f:
            article_data = json.load(f)

        # Update with external backlinks
        article_data["external_backlinks"] = [bl.model_dump() for bl in external_backlinks]
        article_data["external_backlinks_generated_at"] = datetime.now().isoformat()

        # Write back to file
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(article_data, f, ensure_ascii=False, indent=2)

    def save_all_backlinks_to_article(self, year: int, month: int, filename: str,
                                      backlinks: List[BacklinkSuggestion],
                                      external_backlinks: List[BacklinkSuggestion]) -> None:
        """
        Save both internal and external backlinks to article JSON file in ONE operation.
        This prevents race conditions from multiple write operations.

        Args:
            year: Article year
            month: Article month
            filename: Article filename
            backlinks: List of internal backlink suggestions
            external_backlinks: List of external backlink suggestions
        """
        filepath = DATA_DIR / str(year) / f"{month:02d}" / filename

        if not filepath.exists():
            raise FileNotFoundError(f"Article file not found: {filepath}")

        # Read existing article data
        with open(filepath, 'r', encoding='utf-8') as f:
            article_data = json.load(f)

        # Update with both backlinks in one operation
        if backlinks:
            article_data["backlinks"] = [bl.model_dump() for bl in backlinks]
            article_data["backlinks_generated_at"] = datetime.now().isoformat()
            article_data["backlinks_provider"] = "gemini-local"

        if external_backlinks:
            article_data["external_backlinks"] = [bl.model_dump() for bl in external_backlinks]
            article_data["external_backlinks_generated_at"] = datetime.now().isoformat()

        # Write back to file once
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(article_data, f, ensure_ascii=False, indent=2)
