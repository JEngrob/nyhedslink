"""Utility functions for the Randers news scraper."""
from datetime import datetime
from typing import Optional


def parse_date_string(date_str: Optional[str]) -> Optional[datetime]:
    """
    Parse a date string to datetime object.
    Supports ISO format with or without timezone.

    Args:
        date_str: Date string to parse

    Returns:
        Datetime object or None if parsing fails
    """
    if not date_str:
        return None

    try:
        # Try ISO format with timezone
        if 'T' in date_str:
            return datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        else:
            # Try date-only format
            return datetime.strptime(date_str[:10], '%Y-%m-%d')
    except (ValueError, AttributeError):
        return None


def get_year_month_from_date(date_str: Optional[str]) -> tuple[int, int]:
    """
    Extract year and month from date string.

    Args:
        date_str: Date string to parse

    Returns:
        Tuple of (year, month), defaults to current date if parsing fails
    """
    date_obj = parse_date_string(date_str)

    if date_obj:
        return date_obj.year, date_obj.month
    else:
        # Fallback to current date
        now = datetime.now()
        return now.year, now.month


def get_sort_key_from_article(article: dict) -> datetime:
    """
    Get sort key for article based on publication_date.

    Args:
        article: Article dictionary

    Returns:
        Datetime object for sorting (datetime.min if no valid date found)
    """
    pub_date = article.get("publication_date")
    if not pub_date:
        # If no publication date, use last_modified or scraped_at as fallback
        pub_date = article.get("last_modified") or article.get("scraped_at")

    if not pub_date:
        return datetime.min

    date_obj = parse_date_string(pub_date)
    return date_obj if date_obj else datetime.min
