"""Data models for news articles with validation."""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator


class BacklinkSuggestion(BaseModel):
    """
    Model for a backlink suggestion.

    Validated fields ensure data quality and prevent injection attacks.
    """
    url: str = Field(
        ...,
        min_length=8,
        max_length=2048,
        description="URL to backlink target (must be from randers.dk domain)"
    )
    description: str = Field(
        ...,
        min_length=10,
        max_length=1000,
        description="Description of what the page is about and why it's relevant"
    )
    anchor_text: str = Field(
        ...,
        min_length=5,
        max_length=200,
        description="Active, readable link text to use in the article"
    )

    @field_validator('url')
    @classmethod
    def validate_url_format(cls, v: str) -> str:
        """Ensure URL starts with http or https."""
        if not v.startswith(('http://', 'https://')):
            raise ValueError('URL must start with http:// or https://')
        return v

    @field_validator('anchor_text')
    @classmethod
    def validate_anchor_text(cls, v: str) -> str:
        """Ensure anchor text doesn't contain dangerous patterns."""
        dangerous_patterns = ['<script', 'javascript:', 'on\w+\s*=']
        for pattern in dangerous_patterns:
            if pattern in v.lower():
                raise ValueError(f'Anchor text contains dangerous pattern: {pattern}')
        return v


class NewsArticle(BaseModel):
    """
    Model for a news article with comprehensive validation.

    All fields are validated to ensure data quality and security.
    """
    url: str = Field(
        ...,
        min_length=8,
        max_length=2048,
        description="Article URL"
    )
    title: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Article title"
    )
    publication_date: Optional[str] = Field(
        None,
        max_length=50,
        description="Publication date (ISO format preferred)"
    )
    teaser: Optional[str] = Field(
        None,
        max_length=2000,
        description="Article teaser or summary"
    )
    content_markdown: str = Field(
        ...,
        max_length=10_000_000,  # 10MB max
        description="Article content in Markdown format"
    )
    last_modified: Optional[str] = Field(
        None,
        max_length=50,
        description="Last modified date from sitemap"
    )
    scraped_at: str = Field(
        ...,
        max_length=50,
        description="Timestamp when article was scraped"
    )
    year: int = Field(
        ...,
        ge=1970,
        le=2100,
        description="Article year (for filing)"
    )
    month: int = Field(
        ...,
        ge=1,
        le=12,
        description="Article month (for filing)"
    )
    backlinks: Optional[List[BacklinkSuggestion]] = Field(
        None,
        max_length=100,  # Max 100 backlinks
        description="AI-generated backlink suggestions"
    )
    backlinks_generated_at: Optional[str] = Field(
        None,
        max_length=50,
        description="Timestamp when backlinks were generated"
    )

    @field_validator('url')
    @classmethod
    def validate_url_format(cls, v: str) -> str:
        """Ensure URL is properly formatted."""
        if not v.startswith(('http://', 'https://')):
            raise ValueError('URL must start with http:// or https://')
        return v

    @field_validator('title', 'teaser', 'content_markdown')
    @classmethod
    def strip_whitespace(cls, v: Optional[str]) -> Optional[str]:
        """Strip leading/trailing whitespace from text fields."""
        if v is None:
            return v
        return v.strip()

    @field_validator('content_markdown')
    @classmethod
    def validate_content_not_empty(cls, v: str) -> str:
        """Ensure content is not empty."""
        if not v or len(v.strip()) < 10:
            raise ValueError('Content must be at least 10 characters')
        return v
