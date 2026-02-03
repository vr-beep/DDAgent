"""Google Sheets service for fetching public spreadsheet data."""

import re
from typing import Optional
from urllib.parse import urlparse

import aiohttp

from utils.logging import get_logger

logger = get_logger(__name__)


class GoogleSheetsService:
    """Service for fetching public Google Sheets data."""

    # Patterns to extract spreadsheet ID from various URL formats
    URL_PATTERNS = [
        r"docs\.google\.com/spreadsheets/d/([a-zA-Z0-9_-]+)",
        r"spreadsheets/d/([a-zA-Z0-9_-]+)",
    ]

    def __init__(self, timeout: int = 30):
        """Initialize Google Sheets service.

        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = aiohttp.ClientTimeout(total=timeout)

    def extract_spreadsheet_id(self, url: str) -> Optional[str]:
        """Extract spreadsheet ID from Google Sheets URL.

        Args:
            url: Google Sheets URL

        Returns:
            Spreadsheet ID or None if not found
        """
        for pattern in self.URL_PATTERNS:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None

    async def fetch_sheet_as_text(self, url: str) -> str:
        """Fetch public Google Sheet as CSV text.

        Args:
            url: Google Sheets URL

        Returns:
            CSV content as text

        Raises:
            ValueError: If URL is invalid or sheet is not accessible
        """
        spreadsheet_id = self.extract_spreadsheet_id(url)
        if not spreadsheet_id:
            raise ValueError("Invalid Google Sheets URL")

        # Public export URL for CSV format
        export_url = (
            f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
            f"/export?format=csv"
        )

        logger.info("fetching_google_sheet", spreadsheet_id=spreadsheet_id)

        try:
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.get(export_url) as response:
                    if response.status == 200:
                        content = await response.text()
                        logger.info(
                            "sheet_fetched",
                            spreadsheet_id=spreadsheet_id,
                            content_length=len(content),
                        )
                        return content
                    elif response.status == 404:
                        raise ValueError(
                            "Sheet not found. Check the URL is correct."
                        )
                    elif response.status == 403:
                        raise ValueError(
                            "Cannot access sheet. "
                            "Make sure it's set to 'Anyone with link can view'."
                        )
                    else:
                        raise ValueError(
                            f"Failed to fetch sheet (HTTP {response.status})"
                        )

        except aiohttp.ClientError as e:
            logger.error("sheet_fetch_error", error=str(e))
            raise ValueError(f"Network error: {e}")
