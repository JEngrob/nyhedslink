"""Gemini service for generating backlinks using local pages and Structured Outputs."""
import json
import re
import logging
import requests
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Set, Dict, Tuple
from urllib.parse import urlparse

from google import genai
from google.genai import types

from backend.config import GEMINI_API_KEY, GEMINI_MODEL, PROMPTS_DIR, DATA_DIR, PAGES_DIR
from backend.models import BacklinkSuggestion, BacklinkResult, BacklinkCandidate, ExternalBacklinkResult

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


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
        Search local pages for relevant backlink candidates.
        
        Args:
            article_title: Article title
            article_content: Article content
            max_candidates: Maximum number of candidates to return
            
        Returns:
            List of candidate pages with url, title, content_preview, and score
        """
        print("\n" + "=" * 80)
        print(f"[BACKLINK] Starting backlink generation")
        print(f"[ARTICLE] Title: {article_title}")
        print(f"[ARTICLE] Content length: {len(article_content)} characters")
        
        # Extract keywords
        keywords = self._extract_keywords(article_title, article_content)
        print(f"[KEYWORDS] Extracted {len(keywords)} keywords: {', '.join(keywords[:10])}...")
        print("-" * 80)
        
        # Load all pages
        all_pages = self._load_all_pages()
        
        if not all_pages:
            print("[WARNING] No pages found in data/pages/")
            return []
        
        # Score each page
        scored_pages = []
        for page_data in all_pages:
            score = self._calculate_relevance(keywords, page_data)
            if score > 0:
                scored_pages.append({
                    "url": page_data["url"],
                    "title": page_data["title"],
                    "content_preview": page_data.get("content_markdown", "")[:300],
                    "score": score
                })
        
        # Sort by score (highest first) and take top candidates
        scored_pages.sort(key=lambda x: x["score"], reverse=True)
        candidates = scored_pages[:max_candidates]
        
        print(f"[SEARCH] Found {len(scored_pages)} pages with matches, selected top {len(candidates)}")
        if candidates:
            print("[CANDIDATES] Top candidates:")
            for i, c in enumerate(candidates[:5], 1):
                print(f"  {i}. (score={c['score']}) {c['title'][:50]}")
        print("-" * 80)
        
        return candidates
    
    def _verify_url(self, url: str, timeout: int = 5) -> bool:
        """
        Verify that a URL is accessible with HTTP HEAD request.
        
        Args:
            url: URL to verify
            timeout: Timeout in seconds
            
        Returns:
            True if URL returns HTTP 200-399, False otherwise
        """
        try:
            response = requests.head(url, timeout=timeout, allow_redirects=True)
            return 200 <= response.status_code < 400
        except Exception as e:
            logger.debug(f"URL verification failed for {url}: {e}")
            return False
    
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
        
        print("\n[SUBSITE EXTRACTION] Parsing subsite URLs from local pages...")
        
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
                        print(f"[VERIFY] Checking subsite from local page: {normalized_url}...")
                        verified = self._verify_url(normalized_url)
                        
                        if verified:
                            print(f"[VERIFY] OK - {normalized_url}")
                            # Higher score for subsites - they are very relevant when found
                            # Extract institution name from domain if possible
                            domain_name = domain.replace('.randers.dk', '')
                            subsites.append({
                                "url": normalized_url,
                                "title": f"{domain_name.replace('-', ' ').title()} - Institutionens egen hjemmeside",
                                "content_preview": f"Institutionens officielle subsite. Fundet via: {candidate['title']}",
                                "score": 9,  # Very high score - subsites are highly relevant
                                "source": "local_page_link",
                                "verified": True
                            })
                        else:
                            print(f"[VERIFY] FAILED - {normalized_url} (not accessible)")
        
        print(f"[SUBSITE EXTRACTION] Found {len(subsites)} verified subsite(s) from local pages")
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
        print("\n[INSTITUTION IDENTIFICATION] Identifying institution names...")
        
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
            
            print(f"[INSTITUTION IDENTIFICATION] Found {len(institution_names)} institution(s): {institution_names}")
            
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
                    print(f"[VERIFY] Checking constructed subsite: {potential_url} (from '{institution_name}')...")
                    
                    verified = self._verify_url(potential_url)
                    
                    if verified:
                        print(f"[VERIFY] OK - {potential_url}")
                        # Extract domain name for better title
                        parsed = urlparse(potential_url)
                        domain_name = parsed.netloc.replace('.randers.dk', '').replace('-', ' ').title()
                        verified_subsites.append({
                            "url": potential_url,
                            "title": f"{domain_name} - Institutionens egen hjemmeside",
                            "content_preview": f"Institutionens officielle subsite. Identificeret fra artikel: {institution_name}",
                            "score": 8,  # High score - constructed and verified
                            "source": "institution_name",
                            "verified": True
                        })
                    else:
                        print(f"[VERIFY] FAILED - {potential_url} (not accessible)")
            
            print(f"[INSTITUTION IDENTIFICATION] Verified {len(verified_subsites)} subsite(s) from institution names")
            return verified_subsites
            
        except Exception as e:
            logger.error(f"Error identifying institution subsites: {e}")
            print(f"[INSTITUTION IDENTIFICATION] Error: {e}")
            return []
    
    def _extract_urls_from_grounding(self, grounding_metadata) -> List[Tuple[str, Optional[str]]]:
        """
        Extract URLs from Gemini's grounding metadata.
        
        Args:
            grounding_metadata: Grounding metadata from Gemini response
            
        Returns:
            List of (url, search_query) tuples
        """
        urls = []
        
        try:
            # Extract search queries
            search_queries = []
            if hasattr(grounding_metadata, 'web_search_queries'):
                search_queries = list(grounding_metadata.web_search_queries) if grounding_metadata.web_search_queries else []
            
            # Extract grounding chunks (URLs from Google Search)
            if hasattr(grounding_metadata, 'grounding_chunks'):
                grounding_chunks = list(grounding_metadata.grounding_chunks) if grounding_metadata.grounding_chunks else []
                
                for chunk in grounding_chunks:
                    try:
                        if hasattr(chunk, 'web') and hasattr(chunk.web, 'uri'):
                            uri = chunk.web.uri
                            if uri:
                                # Try to associate with a search query (use first one as fallback)
                                query = search_queries[0] if search_queries else None
                                urls.append((uri, query))
                    except Exception as e:
                        logger.debug(f"Error extracting URL from chunk: {e}")
                        continue
        except Exception as e:
            logger.warning(f"Error extracting URLs from grounding metadata: {e}")
        
        return urls
    
    def search_subsites_with_google(self, keywords: List[str], max_results: int = 10) -> List[Dict]:
        """
        Search for subsites using Google Search Grounding.
        
        Args:
            keywords: List of keywords from article
            max_results: Maximum number of results to return
            
        Returns:
            List of candidate dicts with url, title (from URL), verified status
        """
        print("\n[GOOGLE SEARCH] Searching for subsites on *.randers.dk...")
        
        # Build search query
        search_query = f"site:*.randers.dk {' '.join(keywords[:5])}"
        print(f"[GOOGLE SEARCH] Query: {search_query}")
        
        try:
            # Call Gemini with Google Search tool
            response = self.client.models.generate_content(
                model=self.model,
                contents=f"Find relevant pages on Randers Kommune subsites about: {search_query}",
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.3
                )
            )
            
            # Extract URLs from grounding metadata
            candidates = []
            
            if hasattr(response, 'candidates') and len(response.candidates) > 0:
                candidate = response.candidates[0]
                if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                    urls = self._extract_urls_from_grounding(candidate.grounding_metadata)
                    
                    print(f"[GOOGLE SEARCH] Found {len(urls)} URLs from Google Search")
                    
                    for url, query in urls[:max_results]:
                        # Debug: Print all URLs found
                        parsed = urlparse(url)
                        domain = parsed.netloc.lower()
                        print(f"[DEBUG] URL: {url} (domain: {domain})")
                        
                        # Filter: Only subsites (*.randers.dk but not www.randers.dk)
                        if domain.endswith('.randers.dk') and domain != 'www.randers.dk' and domain != 'randers.dk':
                            # Verify URL
                            print(f"[VERIFY] Checking {url}...")
                            verified = self._verify_url(url)
                            
                            if verified:
                                print(f"[VERIFY] OK - {url}")
                                candidates.append({
                                    "url": url,
                                    "title": f"Subsite: {domain}",
                                    "content_preview": f"Found via Google Search: {query or 'N/A'}",
                                    "score": 5,  # Medium score - not as trusted as local pages
                                    "source": "google_search",
                                    "verified": True
                                })
                            else:
                                print(f"[VERIFY] FAILED - {url} (not accessible)")
                        else:
                            print(f"[SKIP] Not a subsite: {domain}")
            
            print(f"[GOOGLE SEARCH] Added {len(candidates)} verified subsite(s)")
            return candidates
            
        except Exception as e:
            logger.error(f"Error searching subsites with Google: {e}")
            print(f"[GOOGLE SEARCH] Error: {e}")
            return []
    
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
                print("[RESULT] No candidate pages found - returning empty list")
                print("=" * 80 + "\n")
                return []
            
            print(f"\n[COMBINED] Total candidates: {len(all_candidates)} ({len(local_candidates)} local + {len(subsites_from_local)} subsites from local pages + {len(subsites_from_institutions)} subsites from institutions + {len(google_candidates)} from Google Search)")
            
            # Log subsites found
            if subsites_from_local:
                print("[SUBSITES] Subsites found from local pages:")
                for sub in subsites_from_local[:5]:
                    print(f"  - {sub['url']}")
            
            print("-" * 80)
            
            # Step 4: Prepare prompt for Gemini
            # Prioritize subsites by putting them first in the list
            # Sort: subsites first, then local pages
            sorted_candidates = sorted(
                all_candidates,
                key=lambda x: (x.get("source") != "local_page_link" and x.get("source") != "institution_name", x.get("score", 0)),
                reverse=True
            )
            
            # Simplify candidates for the prompt (remove score, keep essentials)
            candidates_for_prompt = [
                {
                    "url": c["url"],
                    "title": c["title"],
                    "content_preview": c["content_preview"][:200],
                    "source": c.get("source", "local")
                }
                for c in sorted_candidates[:20]  # Limit to top 20 to avoid token overflow
            ]
            
            # Log what we're sending to Gemini
            subsite_count = sum(1 for c in candidates_for_prompt if c.get("source") in ["local_page_link", "institution_name"])
            print(f"[GEMINI INPUT] Sending {len(candidates_for_prompt)} candidates ({subsite_count} subsites)")
            
            prompt = f"""Du er en SEO-strateg for Randers Kommune. Din opgave er at analysere sammenhængen mellem en nyhedsartikel og kandidat-sider, og vælge de mest relevante backlinks.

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

## OUTPUT (1-5 backlinks, sorteret efter relevans)

For hver valgt side:
- url: PRÆCIS URL fra kandidat-listen
- relevance_score: 1-10 (hvor naturligt føles det for en borger at klikke)
- anchor_text: Aktiv linktekst (5-15 ord) der beskriver hvad læseren finder
- description: Kort forklaring af relevansen (10-30 ord)

## ANCHOR TEXT

Gode: "Læs mere om vandforsyning i dit område", "Tilmeld dig arrangementet", "Se byrådets beslutninger"
Undgå: "Klik her", "Læs mere", generiske tekster

## VIGTIGT

- Vælg KUN URLs fra kandidat-listen
- Returner færre end 5 hvis ikke nok er relevante
- Returner tom liste hvis ingen er relevante
- Kvalitet over kvantitet"""

            print("[GEMINI] Sending candidates to Gemini for evaluation...")
            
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
                print(f"[ERROR] Failed to parse Gemini response: {e}")
                print(f"[DEBUG] Raw response: {response.text[:500]}")
                return []
            
            # Step 5: Validate and convert to BacklinkSuggestion
            # Create mapping of URLs to their source and verified status
            url_metadata = {c["url"]: {"source": c.get("source", "local"), "verified": c.get("verified", True)} for c in all_candidates}
            valid_urls = set(url_metadata.keys())
            
            validated_backlinks = []
            for bl in result.backlinks[:5]:  # Max 5
                # Verify URL is from our candidate list
                if bl.url not in valid_urls:
                    print(f"[WARNING] Gemini suggested URL not in candidates: {bl.url}")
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
            
            # Final summary
            print("\n[RESULT] " + "=" * 70)
            print(f"[RESULT] Generated {len(validated_backlinks)} backlink(s)")
            if validated_backlinks:
                for i, bl in enumerate(validated_backlinks, 1):
                    source_label = f" [{bl.source}]" if bl.source == "google_search" else ""
                    print(f"  {i}. (score={bl.relevance_score}){source_label} {bl.anchor_text[:40]}...")
                    print(f"     URL: {bl.url}")
            print("=" * 80 + "\n")
            
            return validated_backlinks
            
        except Exception as e:
            print(f"\n[ERROR] Exception during backlink generation: {e}")
            logger.error(f"Error generating backlinks: {e}")
            raise
    
    def search_external_links_with_google(self, keywords: List[str], max_results: int = 10) -> List[Dict]:
        """
        Search for external links using Google Search Grounding.
        
        Args:
            keywords: List of keywords from article
            max_results: Maximum number of results to return
            
        Returns:
            List of candidate dicts with url, title, content_preview, verified status
        """
        print("\n[EXTERNAL GOOGLE SEARCH] Searching for external links...")
        
        # Build search query - search broadly for relevant external sites
        search_query = f"{' '.join(keywords[:5])}"
        print(f"[EXTERNAL GOOGLE SEARCH] Query: {search_query}")
        
        try:
            # Call Gemini with Google Search tool
            response = self.client.models.generate_content(
                model=self.model,
                contents=f"Find relevant external websites and resources about: {search_query}",
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.3
                )
            )
            
            # Extract URLs from grounding metadata
            candidates = []
            
            if hasattr(response, 'candidates') and len(response.candidates) > 0:
                candidate = response.candidates[0]
                if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                    urls = self._extract_urls_from_grounding(candidate.grounding_metadata)
                    
                    print(f"[EXTERNAL GOOGLE SEARCH] Found {len(urls)} URLs from Google Search")
                    
                    for url, query in urls[:max_results]:
                        parsed = urlparse(url)
                        domain = parsed.netloc.lower()
                        
                        # Filter: Exclude randers.dk (already covered by internal backlinks)
                        if domain.endswith('.randers.dk') or domain == 'randers.dk':
                            print(f"[SKIP] Local site: {domain}")
                            continue
                        
                        # Only include reasonable domains (exclude very short or weird domains)
                        if len(domain) < 5:
                            print(f"[SKIP] Too short domain: {domain}")
                            continue
                        
                        print(f"[DEBUG] External URL: {url} (domain: {domain})")
                        
                        # Verify URL
                        print(f"[VERIFY] Checking external URL: {url}...")
                        verified = self._verify_url(url, timeout=3)
                        
                        if verified:
                            print(f"[VERIFY] OK - {url}")
                            candidates.append({
                                "url": url,
                                "title": f"{domain}",
                                "content_preview": f"External resource about: {query or 'related topic'}",
                                "score": 5,
                                "source": "external_google_search",
                                "verified": True
                            })
                        else:
                            print(f"[VERIFY] FAILED - {url} (not accessible)")
            
            print(f"[EXTERNAL GOOGLE SEARCH] Added {len(candidates)} verified external link(s)")
            return candidates
            
        except Exception as e:
            logger.error(f"Error searching external links with Google: {e}")
            print(f"[EXTERNAL GOOGLE SEARCH] Error: {e}")
            return []
    
    def generate_external_backlinks(self, article_title: str, article_teaser: str, article_content: str) -> List[BacklinkSuggestion]:
        """
        Generate external backlinks for an article using Google Search.
        
        This method:
        1. Searches for relevant external websites using Google Search Grounding
        2. Verifies all URLs with HTTP check
        3. Sends candidates to Gemini for evaluation with high relevance requirements
        4. Returns 0-3 backlinks, sorted by relevance (only very relevant ones)
        
        Args:
            article_title: Article title
            article_teaser: Article teaser
            article_content: Article content in markdown
            
        Returns:
            List of external backlink suggestions (max 3, sorted by relevance)
        """
        try:
            # Step 1: Extract keywords
            keywords = self._extract_keywords(article_title, article_content)
            print(f"[EXTERNAL BACKLINKS] Extracted {len(keywords)} keywords: {', '.join(keywords[:10])}...")
            
            # Step 2: Search for external links with Google
            external_candidates = self.search_external_links_with_google(keywords, max_results=10)
            
            if not external_candidates:
                print("[EXTERNAL BACKLINKS] No external candidate links found - returning empty list")
                print("=" * 80 + "\n")
                return []
            
            print(f"\n[EXTERNAL BACKLINKS] Found {len(external_candidates)} candidate(s)")
            print("-" * 80)
            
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

Analyser disse kandidater og vælg kun dem der har STÆRK relevans til nyheden (score 8+).
Hvis ingen kandidater er tilstrækkeligt relevante, returner tom liste.
Returner maksimalt 3 eksterne backlinks, sorteret efter relevans."""

            print("[GEMINI] Sending external candidates to Gemini for evaluation...")
            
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
                print(f"[ERROR] Failed to parse Gemini response: {e}")
                print(f"[DEBUG] Raw response: {response.text[:500]}")
                return []
            
            # Step 6: Validate and convert to BacklinkSuggestion
            url_metadata = {c["url"]: {"source": c.get("source", "external"), "verified": c.get("verified", True)} for c in external_candidates}
            valid_urls = set(url_metadata.keys())
            
            validated_backlinks = []
            for bl in result.external_backlinks[:3]:  # Max 3 external links
                # Verify URL is from our candidate list
                if bl.url not in valid_urls:
                    print(f"[WARNING] Gemini suggested URL not in candidates: {bl.url}")
                    continue
                
                # Only accept high relevance scores for external links (8+)
                if bl.relevance_score < 8:
                    print(f"[SKIP] Relevance score too low ({bl.relevance_score}): {bl.url}")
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
            
            # Final summary
            print("\n[EXTERNAL RESULT] " + "=" * 70)
            print(f"[EXTERNAL RESULT] Generated {len(validated_backlinks)} external backlink(s)")
            if validated_backlinks:
                for i, bl in enumerate(validated_backlinks, 1):
                    print(f"  {i}. (score={bl.relevance_score}) {bl.anchor_text[:40]}...")
                    print(f"     URL: {bl.url}")
            print("=" * 80 + "\n")
            
            return validated_backlinks
            
        except Exception as e:
            print(f"\n[ERROR] Exception during external backlink generation: {e}")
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
