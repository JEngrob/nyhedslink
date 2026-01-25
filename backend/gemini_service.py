"""Gemini service for generating backlinks for news articles."""
import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

from google import genai
from google.genai import types

from backend.config import GEMINI_API_KEY, GEMINI_MODEL, PROMPTS_DIR, DATA_DIR
from backend.models import BacklinkSuggestion


class GeminiBacklinkService:
    """Service for generating backlinks using Google Gemini 3 Pro with Google Search."""
    
    def __init__(self):
        """Initialize Gemini client."""
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not found in environment variables")
        self.client = genai.Client(api_key=GEMINI_API_KEY)
        self.model = GEMINI_MODEL
    
    def load_prompt_template(self) -> str:
        """Load prompt template from markdown file."""
        prompt_file = PROMPTS_DIR / "backlink_generation.md"
        if not prompt_file.exists():
            raise FileNotFoundError(f"Prompt template not found: {prompt_file}")
        
        with open(prompt_file, 'r', encoding='utf-8') as f:
            return f.read()
    
    def format_prompt(self, template: str, article_title: str, article_teaser: str, article_content: str) -> str:
        """Format prompt template with article data."""
        return template.format(
            article_title=article_title,
            article_teaser=article_teaser or "",
            article_content_markdown=article_content
        )
    
    def validate_randers_domain(self, url: str) -> bool:
        """Validate that URL belongs to randers.dk domain or any subsites (*.randers.dk)."""
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()
            # Check if it's randers.dk, www.randers.dk, or any subsite
            return domain == "randers.dk" or domain == "www.randers.dk" or domain.endswith(".randers.dk")
        except Exception:
            return False
    
    def extract_json_from_response(self, text: str) -> Optional[dict]:
        """Extract JSON from Gemini response text."""
        # Try to find JSON in the response
        # Look for JSON code blocks
        json_match = re.search(r'```json\s*(\{.*?\})\s*```', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass
        
        # Try to find JSON object directly
        json_match = re.search(r'\{.*"backlinks".*\}', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass
        
        # Try to parse entire text as JSON
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        
        return None
    
    def generate_backlinks(self, article_title: str, article_teaser: str, article_content: str) -> List[BacklinkSuggestion]:
        """
        Generate backlinks for an article using Gemini 3 Pro with Google Search.
        
        Args:
            article_title: Article title
            article_teaser: Article teaser
            article_content: Article content in markdown
            
        Returns:
            List of backlink suggestions
        """
        # Load and format prompt
        template = self.load_prompt_template()
        prompt = self.format_prompt(template, article_title, article_teaser or "", article_content)
        
        # Add instruction to use Google Search for finding actual pages
        search_instruction = """
VIGTIG INSTRUKTION:
Brug Google Search til at finde FAKTISKE eksisterende sider på randers.dk domænet.
Søg med "site:randers.dk" eller "site:*.randers.dk" for at finde relevante sider.
Verificér at URL'erne du foreslår faktisk eksisterer ved at søge efter dem.
"""
        
        full_prompt = search_instruction + "\n\n" + prompt
        
        # System instruction for Gemini
        system_instruction = """Du er en SEO-ekspert der hjælper med at finde relevante interne backlinks til randers.dk-domænet og ALLE dets subsites (f.eks. naturcenter.randers.dk, birkebo.randers.dk, svalebo.randers.dk, osv.).

VIGTIGT: Brug Google Search til at finde FAKTISKE eksisterende sider på randers.dk. Søg med "site:randers.dk" efterfulgt af relevante søgeord for at finde sider der matcher artikelens emne.

Returner altid JSON i det specifikerede format med faktiske URLs du har fundet via søgning."""
        
        try:
            # Configure the request with Google Search tool
            # Note: thinking_config is only supported by Gemini 3 Pro
            config_params = {
                "system_instruction": system_instruction,
                "tools": [types.Tool(google_search=types.GoogleSearch())],
                "temperature": 0.7
            }
            
            # Add thinking_config only for Gemini 3 Pro models
            if "gemini-3" in self.model.lower():
                config_params["thinking_config"] = types.ThinkingConfig(thinking_level="LOW")
            
            response = self.client.models.generate_content(
                model=self.model,
                contents=full_prompt,
                config=types.GenerateContentConfig(**config_params)
            )
            
            # Extract response content
            content = response.text
            
            # Parse JSON response
            result = self.extract_json_from_response(content)
            
            if not result or "backlinks" not in result:
                raise ValueError("Invalid response format from Gemini")
            
            # Validate and filter backlinks
            validated_backlinks = []
            for backlink_data in result["backlinks"]:
                if "url" not in backlink_data or "anchor_text" not in backlink_data or "description" not in backlink_data:
                    continue
                
                url = backlink_data["url"]
                if not self.validate_randers_domain(url):
                    continue
                
                validated_backlinks.append(BacklinkSuggestion(
                    url=url,
                    description=backlink_data["description"],
                    anchor_text=backlink_data["anchor_text"]
                ))
            
            return validated_backlinks
            
        except Exception as e:
            raise Exception(f"Error generating backlinks with Gemini: {str(e)}")
    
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
        article_data["backlinks"] = [bl.dict() for bl in backlinks]
        article_data["backlinks_generated_at"] = datetime.now().isoformat()
        article_data["backlinks_provider"] = "gemini"
        
        # Write back to file
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(article_data, f, ensure_ascii=False, indent=2)

