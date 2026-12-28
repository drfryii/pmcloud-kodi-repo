"""Lightweight client for the official Premiumize.me REST API.

Uses only the Python standard library (urllib + json) so the add-on requires
zero external Kodi script dependencies and loads quickly on Firestick 4K.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

API_BASE_URL = "https://www.premiumize.me/api"
USER_AGENT = "PMCloud-Kodi/1.0.0"


class PremiumizeAPIError(Exception):
    """Raised when the Premiumize API returns an error or network failure."""


class PremiumizeClient:
    """Client for read-only browsing and streaming from a user's own account."""

    def __init__(self, api_key: str, timeout: int = 15) -> None:
        self.api_key = (api_key or "").strip()
        self.timeout = max(5, int(timeout))

    def _request(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not self.api_key:
            raise PremiumizeAPIError(
                "Premiumize API key is missing. Open PMCloud settings to enter your key."
            )

        query: Dict[str, str] = {"apikey": self.api_key}
        if params:
            for key, value in params.items():
                if value is not None and value != "":
                    query[key] = str(value)

        url = f"{API_BASE_URL}/{endpoint.lstrip('/')}?{urllib.parse.urlencode(query)}"
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise PremiumizeAPIError(
                    "Authentication failed (HTTP {}). Verify your Premiumize API key.".format(
                        exc.code
                    )
                ) from exc
            raise PremiumizeAPIError(
                "Premiumize API returned HTTP {}.".format(exc.code)
            ) from exc
        except urllib.error.URLError as exc:
            raise PremiumizeAPIError(
                "Network error contacting Premiumize: {}".format(exc.reason)
            ) from exc
        except TimeoutError as exc:
            raise PremiumizeAPIError("Request to Premiumize timed out.") from exc

        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise PremiumizeAPIError(
                "Invalid JSON response received from Premiumize."
            ) from exc

        if data.get("status") != "success":
            message = data.get("message") or "Unknown API error."
            raise PremiumizeAPIError("Premiumize error: {}".format(message))

        return data

    def get_account_info(self) -> Dict[str, Any]:
        """Return account details via GET /account/info."""
        return self._request("account/info")

    def list_folder(
        self,
        folder_id: Optional[str] = None,
        include_breadcrumbs: bool = False,
    ) -> Dict[str, Any]:
        """Return folder contents via GET /folder/list."""
        params: Dict[str, Any] = {}
        if folder_id:
            params["id"] = folder_id
        if include_breadcrumbs:
            params["includebreadcrumbs"] = "true"
        return self._request("folder/list", params)

    def get_item_details(self, item_id: str) -> Dict[str, Any]:
        """Return full item details and direct stream links via GET /item/details."""
        if not item_id:
            raise PremiumizeAPIError("Item ID is required.")
        return self._request("item/details", {"id": item_id})

    def search_folder(self, query: str) -> List[Dict[str, Any]]:
        """Search user's cloud files via GET /folder/search."""
        cleaned = (query or "").strip()
        if not cleaned:
            return []
        data = self._request("folder/search", {"q": cleaned})
        return list(data.get("content") or [])

    @staticmethod
    def resolve_stream_url(
        details: Dict[str, Any], prefer_stream_link: bool = True
    ) -> str:
        """Select the best direct HTTPS playback URL from item details."""
        stream_link = details.get("stream_link") or ""
        direct_link = details.get("link") or ""
        if prefer_stream_link and stream_link:
            return str(stream_link)
        return str(direct_link or stream_link)
