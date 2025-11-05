"""Tests for scraper module."""
import pytest
from datetime import datetime
from bs4 import BeautifulSoup

from backend.scraper import NewsScraper
from backend.models import NewsArticle


class TestNewsScraper:
    """Test cases for NewsScraper class."""

    @pytest.fixture
    def scraper(self):
        """Create a scraper instance."""
        return NewsScraper()

    def test_scraper_initialization(self, scraper):
        """Test that scraper initializes correctly."""
        assert scraper.session is not None
        assert scraper.session.headers.get('User-Agent') is not None

    def test_is_news_url_valid(self, scraper):
        """Test that valid news URLs are recognized."""
        valid_urls = [
            "https://www.randers.dk/nyheder/article-slug/",
            "https://www.randers.dk/nyheder/category/article-slug/",
            "https://www.randers.dk/nyheder/2024/test-article",
        ]

        for url in valid_urls:
            assert scraper._is_news_url(url), f"URL should be valid: {url}"

    def test_is_news_url_invalid(self, scraper):
        """Test that invalid URLs are rejected."""
        invalid_urls = [
            "https://www.randers.dk/nyheder/",
            "https://www.randers.dk/nyheder",
            "https://www.randers.dk/om-kommunen/",
            "https://example.com/nyheder/article/",
            "https://www.randers.dk/",
        ]

        for url in invalid_urls:
            assert not scraper._is_news_url(url), f"URL should be invalid: {url}"

    def test_fix_html_entities(self, scraper):
        """Test HTML entity fixing."""
        test_cases = [
            ("Test med &oeslash;", "Test med ø"),
            ("Test med &aring;", "Test med å"),
            ("Test med &aelig;", "Test med æ"),
            ("Test med &Oeslash;", "Test med Ø"),
            ("Test med &Aring;", "Test med Å"),
            ("Test med &Aelig;", "Test med Æ"),
            ("Normal text", "Normal text"),
            ("", ""),
            (None, None),
        ]

        for input_text, expected in test_cases:
            result = scraper._fix_html_entities(input_text)
            assert result == expected, f"Failed for input: {input_text}"

    def test_extract_title_from_h1(self, scraper):
        """Test title extraction from h1 tag."""
        html = """
        <html>
            <head><title>Page Title | Randers.dk</title></head>
            <body>
                <h1>Article Title</h1>
            </body>
        </html>
        """
        soup = BeautifulSoup(html, 'html.parser')
        title = scraper._extract_title(soup)
        assert title == "Article Title"

    def test_extract_title_with_entities(self, scraper):
        """Test title extraction with HTML entities."""
        html = """
        <html>
            <body>
                <h1>R&aring;dhus i R&oeslash;nne</h1>
            </body>
        </html>
        """
        soup = BeautifulSoup(html, 'html.parser')
        title = scraper._extract_title(soup)
        assert "å" in title
        assert "ø" in title

    def test_extract_publication_date_from_meta(self, scraper):
        """Test publication date extraction from meta tag."""
        html = """
        <html>
            <head>
                <meta property="article:published_time" content="2024-01-15T10:30:00Z">
            </head>
            <body></body>
        </html>
        """
        soup = BeautifulSoup(html, 'html.parser')
        date = scraper._extract_publication_date(soup)
        assert date == "2024-01-15T10:30:00Z"

    def test_extract_teaser_from_meta(self, scraper):
        """Test teaser extraction from meta description."""
        html = """
        <html>
            <head>
                <meta name="description" content="This is a test teaser">
            </head>
            <body></body>
        </html>
        """
        soup = BeautifulSoup(html, 'html.parser')
        teaser = scraper._extract_teaser(soup)
        assert teaser == "This is a test teaser"

    def test_clean_markdown_removes_seneste_nyt(self, scraper):
        """Test that 'Seneste nyt' sections are removed from markdown."""
        markdown = """
        # Main Article

        This is content.

        seneste nyt from the website

        More content here.
        """

        cleaned = scraper._clean_markdown(markdown)
        assert "seneste nyt" not in cleaned.lower()

    def test_clean_markdown_preserves_headings(self, scraper):
        """Test that headings are preserved in cleaned markdown."""
        markdown = """
        # Heading 1

        Content here.

        ## Heading 2

        More content.
        """

        cleaned = scraper._clean_markdown(markdown)
        assert "# Heading 1" in cleaned
        assert "## Heading 2" in cleaned


class TestNewsArticleModel:
    """Test cases for NewsArticle model."""

    def test_news_article_creation(self):
        """Test creating a NewsArticle instance."""
        article = NewsArticle(
            url="https://www.randers.dk/nyheder/test/",
            title="Test Article",
            publication_date="2024-01-15",
            teaser="Test teaser",
            content_markdown="# Test\n\nContent here.",
            last_modified="2024-01-15",
            scraped_at=datetime.now().isoformat(),
            year=2024,
            month=1
        )

        assert article.url == "https://www.randers.dk/nyheder/test/"
        assert article.title == "Test Article"
        assert article.year == 2024
        assert article.month == 1

    def test_news_article_optional_fields(self):
        """Test NewsArticle with optional fields."""
        article = NewsArticle(
            url="https://www.randers.dk/nyheder/test/",
            title="Test Article",
            content_markdown="Content",
            scraped_at=datetime.now().isoformat(),
            year=2024,
            month=1
        )

        assert article.publication_date is None
        assert article.teaser is None
        assert article.last_modified is None
