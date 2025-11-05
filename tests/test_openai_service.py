"""Tests for OpenAI service module."""
import pytest
import json

from backend.openai_service import OpenAIBacklinkService
from backend.models import BacklinkSuggestion


class TestOpenAIBacklinkService:
    """Test cases for OpenAIBacklinkService class."""

    def test_validate_randers_domain_valid_urls(self):
        """Test validation of valid randers.dk URLs."""
        # Note: We skip initialization to test validation logic only
        # For full tests, you'd need to mock the OpenAI client

        valid_urls = [
            "https://www.randers.dk/nyheder/test/",
            "https://randers.dk/nyheder/test/",
            "https://naturcenter.randers.dk/",
            "https://birkebo.randers.dk/om-os/",
            "https://svalebo.randers.dk/aktiviteter/",
        ]

        # Create instance without OpenAI key for validation tests
        # This would fail in __init__, so we test the method directly
        validator = OpenAIBacklinkService.__new__(OpenAIBacklinkService)

        for url in valid_urls:
            assert validator.validate_randers_domain(url), f"URL should be valid: {url}"

    def test_validate_randers_domain_invalid_urls(self):
        """Test validation rejects invalid URLs."""
        invalid_urls = [
            "https://example.com/nyheder/test/",
            "https://www.google.com/",
            "https://randers.example.com/",  # Not a subdomain of randers.dk
            "http://malicious-randers.dk/",  # Different domain
        ]

        validator = OpenAIBacklinkService.__new__(OpenAIBacklinkService)

        for url in invalid_urls:
            assert not validator.validate_randers_domain(url), f"URL should be invalid: {url}"

    def test_extract_json_from_code_block(self):
        """Test JSON extraction from markdown code block."""
        text = '''
        Here's the response:
        ```json
        {
            "backlinks": [
                {
                    "url": "https://www.randers.dk/test/",
                    "description": "Test description",
                    "anchor_text": "Test link"
                }
            ]
        }
        ```
        '''

        validator = OpenAIBacklinkService.__new__(OpenAIBacklinkService)
        result = validator.extract_json_from_response(text)

        assert result is not None
        assert "backlinks" in result
        assert len(result["backlinks"]) == 1

    def test_extract_json_from_plain_text(self):
        """Test JSON extraction from plain JSON text."""
        text = '''
        {
            "backlinks": [
                {
                    "url": "https://www.randers.dk/test/",
                    "description": "Test description",
                    "anchor_text": "Test link"
                }
            ]
        }
        '''

        validator = OpenAIBacklinkService.__new__(OpenAIBacklinkService)
        result = validator.extract_json_from_response(text)

        assert result is not None
        assert "backlinks" in result

    def test_extract_json_invalid_response(self):
        """Test JSON extraction returns None for invalid input."""
        invalid_texts = [
            "This is not JSON",
            "```\nNot valid JSON\n```",
            "",
            "{ invalid json }",
        ]

        validator = OpenAIBacklinkService.__new__(OpenAIBacklinkService)

        for text in invalid_texts:
            result = validator.extract_json_from_response(text)
            assert result is None, f"Should return None for invalid input: {text}"


class TestBacklinkSuggestion:
    """Test cases for BacklinkSuggestion model."""

    def test_backlink_suggestion_creation(self):
        """Test creating a BacklinkSuggestion instance."""
        backlink = BacklinkSuggestion(
            url="https://www.randers.dk/test/",
            description="Test description",
            anchor_text="Test link"
        )

        assert backlink.url == "https://www.randers.dk/test/"
        assert backlink.description == "Test description"
        assert backlink.anchor_text == "Test link"

    def test_backlink_suggestion_dict(self):
        """Test BacklinkSuggestion dict conversion."""
        backlink = BacklinkSuggestion(
            url="https://www.randers.dk/test/",
            description="Test description",
            anchor_text="Test link"
        )

        backlink_dict = backlink.dict()

        assert "url" in backlink_dict
        assert "description" in backlink_dict
        assert "anchor_text" in backlink_dict
