"""Tests for utility functions."""
import pytest
from datetime import datetime

from backend.utils import (
    parse_date_string,
    get_year_month_from_date,
    get_sort_key_from_article
)


class TestDateParsing:
    """Test cases for date parsing utilities."""

    def test_parse_date_string_iso_with_timezone(self):
        """Test parsing ISO date with timezone."""
        date_str = "2024-01-15T10:30:00Z"
        result = parse_date_string(date_str)

        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_date_string_iso_without_timezone(self):
        """Test parsing ISO date without timezone."""
        date_str = "2024-01-15T10:30:00"
        result = parse_date_string(date_str)

        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_date_string_date_only(self):
        """Test parsing date-only format."""
        date_str = "2024-01-15"
        result = parse_date_string(date_str)

        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_date_string_none(self):
        """Test parsing None returns None."""
        result = parse_date_string(None)
        assert result is None

    def test_parse_date_string_invalid(self):
        """Test parsing invalid date string returns None."""
        invalid_dates = [
            "not a date",
            "2024-13-45",  # Invalid month/day
            "",
            "abc-def-ghi",
        ]

        for date_str in invalid_dates:
            result = parse_date_string(date_str)
            assert result is None, f"Should return None for invalid date: {date_str}"

    def test_get_year_month_from_date_valid(self):
        """Test extracting year and month from valid date."""
        date_str = "2024-03-15T10:30:00Z"
        year, month = get_year_month_from_date(date_str)

        assert year == 2024
        assert month == 3

    def test_get_year_month_from_date_invalid_fallback(self):
        """Test that invalid date falls back to current date."""
        date_str = "invalid-date"
        year, month = get_year_month_from_date(date_str)

        # Should return current year and month
        now = datetime.now()
        assert year == now.year
        assert month == now.month

    def test_get_year_month_from_date_none_fallback(self):
        """Test that None falls back to current date."""
        year, month = get_year_month_from_date(None)

        # Should return current year and month
        now = datetime.now()
        assert year == now.year
        assert month == now.month


class TestArticleSorting:
    """Test cases for article sorting utilities."""

    def test_get_sort_key_from_article_with_publication_date(self):
        """Test sort key extraction from article with publication_date."""
        article = {
            "publication_date": "2024-01-15T10:30:00Z",
            "title": "Test Article"
        }

        sort_key = get_sort_key_from_article(article)

        assert sort_key.year == 2024
        assert sort_key.month == 1

    def test_get_sort_key_from_article_fallback_to_last_modified(self):
        """Test sort key falls back to last_modified if no publication_date."""
        article = {
            "last_modified": "2024-02-20T10:30:00Z",
            "title": "Test Article"
        }

        sort_key = get_sort_key_from_article(article)

        assert sort_key.year == 2024
        assert sort_key.month == 2

    def test_get_sort_key_from_article_fallback_to_scraped_at(self):
        """Test sort key falls back to scraped_at if no publication_date or last_modified."""
        article = {
            "scraped_at": "2024-03-25T10:30:00Z",
            "title": "Test Article"
        }

        sort_key = get_sort_key_from_article(article)

        assert sort_key.year == 2024
        assert sort_key.month == 3

    def test_get_sort_key_from_article_no_dates(self):
        """Test sort key returns datetime.min if no dates available."""
        article = {
            "title": "Test Article"
        }

        sort_key = get_sort_key_from_article(article)

        assert sort_key == datetime.min

    def test_article_sorting_order(self):
        """Test that articles are sorted correctly by date."""
        articles = [
            {"publication_date": "2024-01-01T10:00:00Z"},
            {"publication_date": "2024-03-01T10:00:00Z"},
            {"publication_date": "2024-02-01T10:00:00Z"},
        ]

        sorted_articles = sorted(articles, key=get_sort_key_from_article, reverse=True)

        # Should be sorted newest first
        assert sorted_articles[0]["publication_date"] == "2024-03-01T10:00:00Z"
        assert sorted_articles[1]["publication_date"] == "2024-02-01T10:00:00Z"
        assert sorted_articles[2]["publication_date"] == "2024-01-01T10:00:00Z"
