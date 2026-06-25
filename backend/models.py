"""Data models for news articles."""
from datetime import datetime
from typing import Optional, List, Dict
from pydantic import BaseModel, Field, HttpUrl


class BacklinkSuggestion(BaseModel):
    """Model for a backlink suggestion (output to API/storage)."""
    url: str
    description: str  # Beskrivelse af hvad siden handler om og hvorfor den er relevant
    anchor_text: str  # Aktiv og læsbar linktekst der kan bruges i nyheden
    relevance_score: int = Field(default=5, ge=1, le=10, description="Relevans score 1-10")
    grounded: bool = True  # Altid True da vi kun bruger lokale verificerede sider eller Google Search
    verified: bool = True  # True hvis URL er verificeret med HTTP check
    source: str = "local"  # "local" eller "google_search"


# Pydantic schemas for Gemini Structured Output
class BacklinkCandidate(BaseModel):
    """A single backlink candidate evaluated by Gemini."""
    url: str = Field(description="URL fra kandidat-listen")
    relevance_score: int = Field(ge=1, le=10, description="Score 1-10, hvor 10 er mest relevant")
    anchor_text: str = Field(description="Aktiv, laesbar linktekst (5-30 ord)")
    description: str = Field(description="Kort forklaring af hvorfor siden er relevant (10-50 ord)")


class BacklinkResult(BaseModel):
    """Gemini's structured output for backlink evaluation."""
    backlinks: List[BacklinkCandidate] = Field(
        default_factory=list,
        description="Liste af 0-6 backlinks, sorteret efter relevans (mest relevant foerst)"
    )


class ExternalBacklinkCandidate(BaseModel):
    """A single external backlink candidate evaluated by Gemini."""
    url: str = Field(description="Ekstern URL")
    relevance_score: int = Field(ge=1, le=10, description="Score 1-10, hvor 10 er mest relevant")
    anchor_text: str = Field(description="Aktiv, læsbar linktekst (5-30 ord)")
    description: str = Field(description="Kort forklaring af hvorfor siden er relevant (10-50 ord)")


class ExternalBacklinkResult(BaseModel):
    """Gemini's structured output for external backlink evaluation."""
    external_backlinks: List[ExternalBacklinkCandidate] = Field(
        default_factory=list,
        description="Liste af 0-5 eksterne backlinks, sorteret efter relevans (mest relevant først)"
    )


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
    external_backlinks: Optional[List[BacklinkSuggestion]] = None
    external_backlinks_generated_at: Optional[str] = None


class NamedEntities(BaseModel):
    """Model for named entities extracted from article."""
    organizations: List[str] = Field(
        default_factory=list,
        description="Eksterne organisationer nævnt i tekst (f.eks. 'Danmarks Indsamling', 'DGI')"
    )
    companies: List[str] = Field(
        default_factory=list,
        description="Virksomheder nævnt i tekst (f.eks. 'PostNord', 'Lauritz.com')"
    )
    events: List[str] = Field(
        default_factory=list,
        description="Events/programmer nævnt i tekst (f.eks. 'Royal Run', 'Kulturnatten')"
    )
    authorities: List[str] = Field(
        default_factory=list,
        description="Myndigheder nævnt i tekst (f.eks. 'Miljøstyrelsen', 'Region Midtjylland')"
    )


class ArticleAnalysis(BaseModel):
    """Model for article pre-analysis result."""
    article_type: str = Field(
        description="Artikel-type: 'praktisk_service', 'event', 'politik', 'institution', 'velgoerenhed', 'andet'"
    )
    key_topics: List[str] = Field(
        default_factory=list,
        description="3-5 vigtigste emner/temaer i artiklen"
    )
    geographic_focus: Optional[str] = Field(
        default=None,
        description="Geografisk fokus hvis relevant (f.eks. 'Assentoft', 'Nordby', 'Hele Randers')"
    )
    target_audience: str = Field(
        description="Target-bruger: 'alle_borgere', 'familier', 'idraetsinteresserede', 'erhvervsdrivende', 'andet'"
    )

