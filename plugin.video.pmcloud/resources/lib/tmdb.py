"""Optional TMDB metadata helper and media filename parser.

When no TMDB API key is configured, filename parsing still cleanly extracts
movie titles/years and TV show/season/episode numbers for Kodi library views.
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

TMDB_API_BASE = "https://api.themoviedb.org/3"
TMDB_IMAGE_POSTER = "https://image.tmdb.org/t/p/w500"
TMDB_IMAGE_FANART = "https://image.tmdb.org/t/p/w1280"
TMDB_CACHE_TTL_SECONDS = 14 * 24 * 3600  # 14 days

_TV_PATTERNS = [
    re.compile(
        r"^(?P<title>.+?)[.\s_-]+[Ss](?P<season>\d{1,2})[Ee](?P<episode>\d{1,3})\b"
    ),
    re.compile(
        r"^(?P<title>.+?)[.\s_-]+(?P<season>\d{1,2})x(?P<episode>\d{1,3})\b",
        re.IGNORECASE,
    ),
]

_MOVIE_YEAR_PATTERN = re.compile(
    r"^(?P<title>.+?)[.\s_(-]+(?P<year>(?:19|20)\d{2})(?:[)\s._-]|$)"
)

_JUNK_TAGS_PATTERN = re.compile(
    r"\b(?:2160p|1080p|720p|480p|4k|uhd|hdr10\+?|hdr|dv|dovi|"
    r"bluray|bdrip|brrip|web-?dl|webrip|hdtv|remux|proper|repack|"
    r"x264|x265|h\.?264|h\.?265|hevc|av1|aac|ac3|eac3|dts(?:-hd)?|truehd|atmos)\b.*$",
    re.IGNORECASE,
)


def _clean_title(raw: str) -> str:
    text = raw.replace(".", " ").replace("_", " ")
    text = _JUNK_TAGS_PATTERN.sub("", text)
    text = re.sub(r"[\[\](){}]", " ", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" -.")
    return text


def parse_filename(filename: str) -> Dict[str, Any]:
    """Parse a video filename into normalized movie or TV episode attributes."""
    stem = os.path.splitext(os.path.basename(filename))[0]

    for pattern in _TV_PATTERNS:
        match = pattern.match(stem)
        if match:
            show_title = _clean_title(match.group("title"))
            return {
                "media_type": "episode",
                "title": show_title or stem,
                "tvshowtitle": show_title or stem,
                "season": int(match.group("season")),
                "episode": int(match.group("episode")),
                "year": 0,
            }

    match = _MOVIE_YEAR_PATTERN.match(stem)
    if match:
        title = _clean_title(match.group("title"))
        return {
            "media_type": "movie",
            "title": title or stem,
            "year": int(match.group("year")),
        }

    cleaned = _clean_title(stem)
    return {
        "media_type": "movie",
        "title": cleaned or stem,
        "year": 0,
    }


class TMDBClient:
    """Optional TMDB v3 metadata enrichment client backed by SQLiteCache."""

    def __init__(
        self,
        api_key: str,
        cache: Any = None,
        language: str = "en-US",
        timeout: int = 10,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.cache = cache
        self.language = (language or "en-US").strip()
        self.timeout = max(5, int(timeout))

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def _get(self, path: str, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        query = {"api_key": self.api_key, "language": self.language}
        query.update(params)
        url = f"{TMDB_API_BASE}/{path.lstrip('/')}?{urllib.parse.urlencode(query)}"
        req = urllib.request.Request(
            url,
            headers={"Accept": "application/json", "User-Agent": "PMCloud-Kodi/1.0.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
            return None

    def lookup_movie(self, title: str, year: int = 0) -> Dict[str, Any]:
        """Look up movie artwork/metadata on TMDB. Returns empty dict if unavailable."""
        if not self.enabled or not title:
            return {}

        cache_key = f"tmdb:movie:{title.lower()}:{year}:{self.language}"
        if self.cache is not None:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached

        params: Dict[str, Any] = {"query": title, "include_adult": "false"}
        if year:
            params["year"] = year

        data = self._get("search/movie", params) or {}
        results = data.get("results") or []
        if not results:
            if self.cache is not None:
                self.cache.set(cache_key, {}, ttl_seconds=24 * 3600)
            return {}

        item = results[0]
        release_date = item.get("release_date") or ""
        parsed_year = int(release_date[:4]) if len(release_date) >= 4 and release_date[:4].isdigit() else year
        meta = {
            "tmdb_id": item.get("id"),
            "title": item.get("title") or title,
            "original_title": item.get("original_title") or "",
            "year": parsed_year,
            "plot": item.get("overview") or "",
            "rating": float(item.get("vote_average") or 0.0),
            "poster": (
                f"{TMDB_IMAGE_POSTER}{item['poster_path']}"
                if item.get("poster_path")
                else ""
            ),
            "fanart": (
                f"{TMDB_IMAGE_FANART}{item['backdrop_path']}"
                if item.get("backdrop_path")
                else ""
            ),
        }
        if self.cache is not None:
            self.cache.set(cache_key, meta, ttl_seconds=TMDB_CACHE_TTL_SECONDS)
        return meta

    def lookup_tv(self, title: str) -> Dict[str, Any]:
        """Look up TV show artwork/metadata on TMDB. Returns empty dict if unavailable."""
        if not self.enabled or not title:
            return {}

        cache_key = f"tmdb:tv:{title.lower()}:{self.language}"
        if self.cache is not None:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached

        data = self._get("search/tv", {"query": title, "include_adult": "false"}) or {}
        results = data.get("results") or []
        if not results:
            if self.cache is not None:
                self.cache.set(cache_key, {}, ttl_seconds=24 * 3600)
            return {}

        item = results[0]
        first_air = item.get("first_air_date") or ""
        parsed_year = int(first_air[:4]) if len(first_air) >= 4 and first_air[:4].isdigit() else 0
        meta = {
            "tmdb_id": item.get("id"),
            "title": item.get("name") or title,
            "tvshowtitle": item.get("name") or title,
            "year": parsed_year,
            "plot": item.get("overview") or "",
            "rating": float(item.get("vote_average") or 0.0),
            "poster": (
                f"{TMDB_IMAGE_POSTER}{item['poster_path']}"
                if item.get("poster_path")
                else ""
            ),
            "fanart": (
                f"{TMDB_IMAGE_FANART}{item['backdrop_path']}"
                if item.get("backdrop_path")
                else ""
            ),
        }
        if self.cache is not None:
            self.cache.set(cache_key, meta, ttl_seconds=TMDB_CACHE_TTL_SECONDS)
        return meta
