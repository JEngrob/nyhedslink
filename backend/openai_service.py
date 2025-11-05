"""OpenAI service for generating backlinks for news articles."""
import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

from openai import OpenAI

from backend.config import OPENAI_API_KEY, OPENAI_MODEL, PROMPTS_DIR, DATA_DIR
from backend.models import BacklinkSuggestion
from backend.logging_config import get_logger
from backend.file_operations import safe_read_json, update_json_file

logger = get_logger(__name__)


class OpenAIBacklinkService:
    """Service for generating backlinks using OpenAI."""
    
    def __init__(self):
        """Initialize OpenAI client."""
        if not OPENAI_API_KEY:
            logger.error("OPENAI_API_KEY not found in environment variables")
            raise ValueError("OPENAI_API_KEY not found in environment variables")
        self.client = OpenAI(api_key=OPENAI_API_KEY)
        self.model = OPENAI_MODEL
        logger.debug(f"OpenAI service initialized with model: {self.model}")
    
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
            # Check if it's randers.dk, www.randers.dk, or any subsite (e.g. naturcenter.randers.dk, birkebo.randers.dk, svalebo.randers.dk, etc.)
            return domain == "randers.dk" or domain == "www.randers.dk" or domain.endswith(".randers.dk")
        except Exception:
            return False
    
    def extract_json_from_response(self, text: str) -> Optional[dict]:
        """Extract JSON from OpenAI response text."""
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
        Generate backlinks for an article using OpenAI.

        Args:
            article_title: Article title
            article_teaser: Article teaser
            article_content: Article content in markdown

        Returns:
            List of backlink suggestions
        """
        logger.info(f"Generating backlinks for article: {article_title}")

        # Load and format prompt
        template = self.load_prompt_template()
        prompt = self.format_prompt(template, article_title, article_teaser or "", article_content)
        
        # Call OpenAI API
        try:
            # Use JSON mode for supported models (gpt-4, gpt-4o, o1, etc.)
            use_json_mode = "gpt-4" in self.model.lower() or "gpt-4o" in self.model.lower() or "o1" in self.model.lower()
            
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "Du er en SEO-ekspert der hjælper med at finde relevante interne backlinks til randers.dk-domænet og ALLE dets subsites (f.eks. naturcenter.randers.dk, birkebo.randers.dk, svalebo.randers.dk, osv.). Returner altid JSON i det specifikerede format. Baser dine forslag på din viden om randers.dk-domænet og alle dets subsites med formatet *.randers.dk."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.7,
                response_format={"type": "json_object"} if use_json_mode else None
            )
            
            # Extract response content
            content = response.choices[0].message.content
            
            # Parse JSON response
            result = self.extract_json_from_response(content)

            if not result or "backlinks" not in result:
                logger.error("Invalid response format from OpenAI")
                raise ValueError("Invalid response format from OpenAI")

            # Validate and filter backlinks
            validated_backlinks = []
            rejected_count = 0
            for backlink_data in result["backlinks"]:
                if "url" not in backlink_data or "anchor_text" not in backlink_data or "description" not in backlink_data:
                    logger.warning(f"Skipping backlink with missing fields: {backlink_data}")
                    rejected_count += 1
                    continue

                url = backlink_data["url"]
                if not self.validate_randers_domain(url):
                    logger.warning(f"Skipping backlink with invalid domain: {url}")
                    rejected_count += 1
                    continue

                validated_backlinks.append(BacklinkSuggestion(
                    url=url,
                    description=backlink_data["description"],
                    anchor_text=backlink_data["anchor_text"]
                ))

            logger.info(f"Generated {len(validated_backlinks)} valid backlinks ({rejected_count} rejected)")
            return validated_backlinks

        except Exception as e:
            logger.error(f"Error generating backlinks: {str(e)}", exc_info=True)
            raise Exception(f"Error generating backlinks: {str(e)}")
    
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
        article_data = safe_read_json(filepath)
        
        # Update with backlinks
        article_data["backlinks"] = [bl.dict() for bl in backlinks]
        article_data["backlinks_generated_at"] = datetime.now().isoformat()
        
        # Write back to file atomically
        update_json_file(filepath, {
            "backlinks": article_data["backlinks"],
            "backlinks_generated_at": article_data["backlinks_generated_at"]
        })

