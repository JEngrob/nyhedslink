"""Tests for configuration module."""
import pytest
from pathlib import Path

from backend import config


class TestConfig:
    """Test cases for configuration."""

    def test_base_directories_exist(self):
        """Test that base directories are configured."""
        assert config.BASE_DIR.exists()
        assert isinstance(config.BASE_DIR, Path)

    def test_data_directory_created(self):
        """Test that data directory is created."""
        assert config.DATA_DIR.exists()
        assert config.DATA_DIR.is_dir()

    def test_prompts_directory_created(self):
        """Test that prompts directory exists."""
        assert config.PROMPTS_DIR.exists()
        assert config.PROMPTS_DIR.is_dir()

    def test_sitemap_url_configured(self):
        """Test that sitemap URL is configured."""
        assert config.SITEMAP_URL == "https://www.randers.dk/sitemap.xml"

    def test_base_url_configured(self):
        """Test that base URL is configured."""
        assert config.BASE_URL == "https://www.randers.dk"

    def test_max_scrape_limit_is_integer(self):
        """Test that MAX_SCRAPE_LIMIT is an integer."""
        assert isinstance(config.MAX_SCRAPE_LIMIT, int)
        assert config.MAX_SCRAPE_LIMIT > 0

    def test_api_host_configured(self):
        """Test that API host is configured."""
        assert config.API_HOST is not None
        assert isinstance(config.API_HOST, str)

    def test_api_port_is_integer(self):
        """Test that API port is an integer."""
        assert isinstance(config.API_PORT, int)
        assert 1 <= config.API_PORT <= 65535

    def test_log_level_valid(self):
        """Test that log level is valid."""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        assert config.LOG_LEVEL in valid_levels

    def test_debug_is_boolean(self):
        """Test that DEBUG is a boolean."""
        assert isinstance(config.DEBUG, bool)
