"""Data models for news articles."""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, HttpUrl


class BacklinkSuggestion(BaseModel):
    """Model for a backlink suggestion."""
    url: str
    description: str  # Beskrivelse af hvad siden handler om og hvorfor den er relevant
    anchor_text: str  # Aktiv og læsbar linktekst der kan bruges i nyheden


class NewsArticle(BaseModel):
    """Model for a news article."""
    url: str
    title: str
    publication_date: Optional[str] = None
    teaser: Optional[str] = None
    content_markdown: str
    last_modified: Optional[str] = None
    scraped_at: str
    year: int
    month: int
    backlinks: Optional[List[BacklinkSuggestion]] = None
    backlinks_generated_at: Optional[str] = None

