"""Kodi 21 (Omega) URL router, directory builder, and InfoTagVideo helper."""

import datetime
import os
import re
import sys
import urllib.parse
from typing import Any, Dict, List, Tuple

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from .cache import SQLiteCache
from .pm_api import PremiumizeAPIError, PremiumizeClient
from .tmdb import TMDBClient, parse_filename

VIDEO_EXTENSIONS = {
    ".mkv",
    ".mp4",
    ".avi",
    ".mov",
    ".wmv",
    ".m4v",
    ".ts",
    ".m2ts",
    ".webm",
    ".mpg",
    ".mpeg",
}


class AddonContext:
    """Loads settings, initializes API client, SQLite cache, and TMDB helper."""

    def __init__(self, handle: int) -> None:
        self.handle = handle
        self.addon = xbmcaddon.Addon()
        self.addon_id = self.addon.getAddonInfo("id")
        self.addon_name = self.addon.getAddonInfo("name")
        self.addon_path = self.addon.getAddonInfo("path")
        self.profile_path = xbmcvfs.translatePath(self.addon.getAddonInfo("profile"))
        os.makedirs(self.profile_path, exist_ok=True)

        self.default_icon = os.path.join(self.addon_path, "icon.png")
        self.default_fanart = os.path.join(self.addon_path, "fanart.jpg")
        self.plugin_url = sys.argv[0] if sys.argv else f"plugin://{self.addon_id}/"

        self.pm_api_key = self.addon.getSetting("pm_api_key").strip()
        self.tmdb_api_key = self.addon.getSetting("tmdb_api_key").strip()
        self.tmdb_language = self.addon.getSetting("tmdb_language").strip() or "en-US"
        self.prefer_stream_link = self._get_bool("prefer_stream_link", True)
        self.show_file_size = self._get_bool("show_file_size", True)
        self.request_timeout = self._get_int("request_timeout", 15)
        self.cache_ttl_minutes = self._get_int("cache_ttl_minutes", 15)
        self.max_scan_depth = self._get_int("max_scan_depth", 4)
        self.public_scraping_enabled = self._get_bool("public_scraping_enabled", True)
        self.public_scraper_module_id = (
            self.addon.getSetting("public_scraper_module_id").strip()
            or "script.module.cocoscrapers"
        )
        self.public_scraper_repository_url = (
            self.addon.getSetting("public_scraper_repository_url").strip()
            or "https://cocojoe2411.github.io/"
        )
        self.public_search_include_year = self._get_bool("public_search_include_year", True)
        self.public_movie_search_action = (
            self.addon.getSetting("public_movie_search_action").strip() or "movieSearchterm"
        )
        self.public_tv_search_action = (
            self.addon.getSetting("public_tv_search_action").strip() or "tvSearchterm"
        )

        self.view_movies = self.addon.getSetting("content_view_movies") or "movies"
        self.view_tv = self.addon.getSetting("content_view_tv") or "tvshows"
        self.view_files = self.addon.getSetting("content_view_files") or "files"

        self.cache = SQLiteCache(self.profile_path, default_ttl_minutes=self.cache_ttl_minutes)
        self.pm = PremiumizeClient(self.pm_api_key, timeout=self.request_timeout)
        self.tmdb = TMDBClient(
            self.tmdb_api_key,
            cache=self.cache,
            language=self.tmdb_language,
            timeout=self.request_timeout,
        )

    def _get_bool(self, setting_id: str, default: bool) -> bool:
        try:
            return self.addon.getSettingBool(setting_id)
        except AttributeError:
            raw = self.addon.getSetting(setting_id).lower()
            if raw in ("true", "1"):
                return True
            if raw in ("false", "0"):
                return False
            return default

    def _get_int(self, setting_id: str, default: int) -> int:
        try:
            return self.addon.getSettingInt(setting_id)
        except AttributeError:
            try:
                return int(self.addon.getSetting(setting_id))
            except (ValueError, TypeError):
                return default

    def build_url(self, **params: Any) -> str:
        clean = {k: str(v) for k, v in params.items() if v is not None and v != ""}
        return f"{self.plugin_url}?{urllib.parse.urlencode(clean)}"

    def notify(self, message: str, heading: str = "", is_error: bool = False) -> None:
        title = heading or self.addon_name
        icon = xbmcgui.NOTIFICATION_ERROR if is_error else self.default_icon
        xbmcgui.Dialog().notification(title, message, icon, 4000)


def _format_size(num_bytes: Any) -> str:
    try:
        size = float(num_bytes)
    except (TypeError, ValueError):
        return ""
    if size <= 0:
        return ""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return ""


def _is_video_item(item: Dict[str, Any]) -> bool:
    if item.get("type") != "file":
        return False
    mime = str(item.get("mime_type") or "")
    if mime.startswith("video/"):
        return True
    name = str(item.get("name") or "")
    ext = os.path.splitext(name)[1].lower()
    return ext in VIDEO_EXTENSIONS


def apply_video_info(list_item: xbmcgui.ListItem, info: Dict[str, Any]) -> None:
    """Apply video metadata using Kodi 21 InfoTagVideo (with legacy fallback)."""
    title = info.get("title") or ""
    year = int(info.get("year") or 0)
    plot = info.get("plot") or ""
    rating = float(info.get("rating") or 0.0)
    media_type = info.get("media_type") or "video"
    season = info.get("season")
    episode = info.get("episode")
    tvshowtitle = info.get("tvshowtitle") or ""
    size = info.get("size")

    if hasattr(list_item, "getVideoInfoTag"):
        tag = list_item.getVideoInfoTag()
        tag.setMediaType(media_type)
        if title:
            tag.setTitle(title)
        if info.get("original_title"):
            tag.setOriginalTitle(str(info["original_title"]))
        if year:
            tag.setYear(year)
        if plot:
            tag.setPlot(plot)
        if rating > 0:
            tag.setRating(rating)
        if tvshowtitle:
            tag.setTvShowTitle(tvshowtitle)
        if season is not None:
            tag.setSeason(int(season))
        if episode is not None:
            tag.setEpisode(int(episode))
        if info.get("sorttitle"):
            tag.setSortTitle(str(info["sorttitle"]))
    else:
        legacy: Dict[str, Any] = {
            "title": title,
            "mediatype": media_type,
        }
        if year:
            legacy["year"] = year
        if plot:
            legacy["plot"] = plot
        if rating > 0:
            legacy["rating"] = rating
        if tvshowtitle:
            legacy["tvshowtitle"] = tvshowtitle
        if season is not None:
            legacy["season"] = int(season)
        if episode is not None:
            legacy["episode"] = int(episode)
        if size:
            legacy["size"] = int(size)
        list_item.setInfo("video", legacy)


def _apply_art(
    list_item: xbmcgui.ListItem,
    ctx: AddonContext,
    poster: str = "",
    fanart: str = "",
) -> None:
    chosen_poster = poster or ctx.default_icon
    chosen_fanart = fanart or ctx.default_fanart
    list_item.setArt(
        {
            "thumb": chosen_poster,
            "icon": chosen_poster,
            "poster": chosen_poster,
            "fanart": chosen_fanart,
        }
    )


def _cached_list_folder(ctx: AddonContext, folder_id: str = "") -> Dict[str, Any]:
    cache_key = f"folder:{folder_id or 'root'}"
    cached = ctx.cache.get(cache_key)
    if cached is not None:
        return cached
    data = ctx.pm.list_folder(folder_id=folder_id or None, include_breadcrumbs=True)
    ctx.cache.set(cache_key, data)
    return data


def _collect_video_files(
    ctx: AddonContext, folder_id: str = "", depth: int = 0
) -> List[Dict[str, Any]]:
    """Recursively gather video items up to max_scan_depth using SQLite cache."""
    if depth > ctx.max_scan_depth:
        return []
    try:
        data = _cached_list_folder(ctx, folder_id)
    except PremiumizeAPIError:
        return []

    items = data.get("content") or []
    videos: List[Dict[str, Any]] = []
    for item in items:
        item_type = item.get("type")
        if item_type == "folder":
            sub_id = str(item.get("id") or "")
            if sub_id:
                videos.extend(_collect_video_files(ctx, sub_id, depth + 1))
        elif _is_video_item(item):
            videos.append(item)
    return videos


def _add_public_search_context(
    ctx: AddonContext,
    list_item: xbmcgui.ListItem,
    media_type: str,
    title: str,
    year: Any = 0,
) -> None:
    """Attach a context-menu action that searches this title in Umbrella."""
    if not ctx.public_scraping_enabled or not title:
        return
    params: Dict[str, Any] = {
        "mode": "public_title_search",
        "media_type": media_type,
        "title": title,
    }
    if year:
        params["year"] = year
    command = f"RunPlugin({ctx.build_url(**params)})"
    label = "Search public sources for this movie" if media_type == "movie" else "Search public sources for this show"
    list_item.addContextMenuItems([(label, command)])


def _add_video_item(
    ctx: AddonContext,
    item: Dict[str, Any],
    parsed: Dict[str, Any],
    meta: Dict[str, Any],
) -> None:
    item_id = str(item.get("id") or "")
    raw_name = str(item.get("name") or "")
    size_bytes = item.get("size") or 0

    display_title = meta.get("title") or parsed.get("title") or raw_name
    if parsed.get("media_type") == "episode":
        season = parsed.get("season", 0)
        episode = parsed.get("episode", 0)
        show = meta.get("tvshowtitle") or parsed.get("tvshowtitle") or display_title
        label = f"{show} - S{season:02d}E{episode:02d}"
    else:
        year = meta.get("year") or parsed.get("year") or 0
        label = f"{display_title} ({year})" if year else display_title

    if ctx.show_file_size:
        size_label = _format_size(size_bytes)
        if size_label:
            label = f"{label}  [COLOR grey][{size_label}][/COLOR]"

    li = xbmcgui.ListItem(label=label, offscreen=True)
    li.setProperty("IsPlayable", "true")

    info: Dict[str, Any] = {
        "title": label if parsed.get("media_type") == "episode" else display_title,
        "original_title": meta.get("original_title", ""),
        "year": meta.get("year") or parsed.get("year") or 0,
        "plot": meta.get("plot") or raw_name,
        "rating": meta.get("rating") or 0.0,
        "media_type": parsed.get("media_type") or "video",
        "tvshowtitle": meta.get("tvshowtitle") or parsed.get("tvshowtitle") or "",
        "season": parsed.get("season"),
        "episode": parsed.get("episode"),
        "size": size_bytes,
    }
    apply_video_info(li, info)
    _apply_art(li, ctx, poster=meta.get("poster", ""), fanart=meta.get("fanart", ""))
    if parsed.get("media_type") == "episode":
        show_title = meta.get("tvshowtitle") or parsed.get("tvshowtitle") or display_title
        _add_public_search_context(li=li, ctx=ctx, media_type="tvshow", title=show_title, year=meta.get("year") or 0)
    else:
        _add_public_search_context(li=li, ctx=ctx, media_type="movie", title=display_title, year=meta.get("year") or parsed.get("year") or 0)

    url = ctx.build_url(mode="play", item_id=item_id)
    xbmcplugin.addDirectoryItem(ctx.handle, url, li, isFolder=False)


def _add_menu_item(
    ctx: AddonContext,
    label: str,
    url: str,
    plot: str = "",
    is_folder: bool = True,
) -> None:
    li = xbmcgui.ListItem(label=label, offscreen=True)
    apply_video_info(li, {"title": label, "plot": plot, "media_type": "video"})
    _apply_art(li, ctx)
    xbmcplugin.addDirectoryItem(ctx.handle, url, li, isFolder=is_folder)


def show_root_menu(ctx: AddonContext) -> None:
    """Display top-level menu nodes suitable for skins and home-screen widgets."""
    xbmcplugin.setContent(ctx.handle, ctx.view_files)
    _add_menu_item(
        ctx,
        "All Cloud Files",
        ctx.build_url(mode="browse"),
        "Browse all folders and video files in your Premiumize cloud.",
    )
    _add_menu_item(
        ctx,
        "Movies",
        ctx.build_url(mode="movies"),
        "Automatically detected movies with optional TMDB artwork.",
    )
    _add_menu_item(
        ctx,
        "TV Shows",
        ctx.build_url(mode="tvshows"),
        "Detected TV series grouped by Show and Season.",
    )
    _add_menu_item(
        ctx,
        "Search / Filter",
        ctx.build_url(mode="search"),
        "Search your Premiumize cloud files by title or keyword.",
    )
    if ctx.public_scraping_enabled:
        _add_menu_item(
            ctx,
            "Search Public Movie Titles",
            ctx.build_url(mode="public_title_search", media_type="movie"),
            "Enter a movie title and search it through Umbrella's configured public providers.",
            is_folder=False,
        )
        _add_menu_item(
            ctx,
            "Search Public TV Titles",
            ctx.build_url(mode="public_title_search", media_type="tvshow"),
            "Enter a TV show title and search it through Umbrella's configured public providers.",
            is_folder=False,
        )
        _add_menu_item(
            ctx,
            "Search Public Sources",
            ctx.build_url(mode="public_scrape"),
            "Open Umbrella to search sources through the configured external scraper module.",
            is_folder=False,
        )
        _add_menu_item(
            ctx,
            "Configure Public Scrapers",
            ctx.build_url(mode="public_scraper_settings"),
            "Check CocoScrapers installation and open Umbrella settings to configure external providers.",
            is_folder=False,
        )
    _add_menu_item(
        ctx,
        "Open Umbrella",
        ctx.build_url(mode="umbrella"),
        "Open the separately installed Umbrella add-on.",
        is_folder=False,
    )
    _add_menu_item(
        ctx,
        "Account Status",
        ctx.build_url(mode="account"),
        "View your Premiumize membership, storage, and fair-use status.",
        is_folder=False,
    )
    _add_menu_item(
        ctx,
        "Settings",
        ctx.build_url(mode="settings"),
        "Configure Premiumize API key, TMDB key, cache TTL, and skin views.",
        is_folder=False,
    )
    _add_menu_item(
        ctx,
        "Clear Local Cache",
        ctx.build_url(mode="clear_cache"),
        "Force refresh all cached folders and TMDB metadata.",
        is_folder=False,
    )
    xbmcplugin.endOfDirectory(ctx.handle, cacheToDisc=False)


def show_folder(ctx: AddonContext, folder_id: str = "") -> None:
    """Browse Premiumize folders and streamable video files."""
    if not ctx.pm_api_key:
        ctx.notify("Enter your Premiumize API key in Settings first.", is_error=True)
        ctx.addon.openSettings()
        xbmcplugin.endOfDirectory(ctx.handle, succeeded=False)
        return

    try:
        data = _cached_list_folder(ctx, folder_id)
    except PremiumizeAPIError as exc:
        ctx.notify(str(exc), is_error=True)
        xbmcplugin.endOfDirectory(ctx.handle, succeeded=False)
        return

    xbmcplugin.setContent(ctx.handle, ctx.view_files)
    items = data.get("content") or []

    folders = sorted(
        (i for i in items if i.get("type") == "folder"),
        key=lambda x: str(x.get("name") or "").lower(),
    )
    videos = sorted(
        (i for i in items if _is_video_item(i)),
        key=lambda x: str(x.get("name") or "").lower(),
    )

    for folder in folders:
        name = str(folder.get("name") or "Folder")
        fid = str(folder.get("id") or "")
        li = xbmcgui.ListItem(label=name, offscreen=True)
        apply_video_info(li, {"title": name, "plot": "Cloud folder", "media_type": "video"})
        _apply_art(li, ctx)
        url = ctx.build_url(mode="browse", folder_id=fid)
        xbmcplugin.addDirectoryItem(ctx.handle, url, li, isFolder=True)

    for item in videos:
        parsed = parse_filename(str(item.get("name") or ""))
        meta: Dict[str, Any] = {}
        if ctx.tmdb.enabled:
            if parsed["media_type"] == "episode":
                meta = ctx.tmdb.lookup_tv(parsed.get("tvshowtitle", ""))
            else:
                meta = ctx.tmdb.lookup_movie(parsed.get("title", ""), parsed.get("year", 0))
        _add_video_item(ctx, item, parsed, meta)

    xbmcplugin.endOfDirectory(ctx.handle, cacheToDisc=True)


def show_movies(ctx: AddonContext) -> None:
    """List detected movie files across the user's cloud storage."""
    if not ctx.pm_api_key:
        ctx.notify("Enter your Premiumize API key in Settings first.", is_error=True)
        xbmcplugin.endOfDirectory(ctx.handle, succeeded=False)
        return

    xbmcplugin.setContent(ctx.handle, ctx.view_movies)
    videos = _collect_video_files(ctx)
    movies: List[Tuple[str, Dict[str, Any], Dict[str, Any]]] = []

    for item in videos:
        parsed = parse_filename(str(item.get("name") or ""))
        if parsed["media_type"] != "movie":
            continue
        sort_key = parsed.get("title", "").lower()
        movies.append((sort_key, item, parsed))

    movies.sort(key=lambda entry: entry[0])
    for _, item, parsed in movies:
        meta = (
            ctx.tmdb.lookup_movie(parsed.get("title", ""), parsed.get("year", 0))
            if ctx.tmdb.enabled
            else {}
        )
        _add_video_item(ctx, item, parsed, meta)

    xbmcplugin.endOfDirectory(ctx.handle, cacheToDisc=True)


def _group_tv_shows(ctx: AddonContext) -> Dict[str, Dict[int, List[Tuple[Dict[str, Any], Dict[str, Any]]]]]:
    """Group detected TV episodes as {show_key: {season_num: [(item, parsed), ...]}}."""
    grouped: Dict[str, Dict[int, List[Tuple[Dict[str, Any], Dict[str, Any]]]]] = {}
    for item in _collect_video_files(ctx):
        parsed = parse_filename(str(item.get("name") or ""))
        if parsed["media_type"] != "episode":
            continue
        show_title = parsed.get("tvshowtitle") or parsed.get("title") or "Unknown Show"
        season_num = int(parsed.get("season") or 0)
        grouped.setdefault(show_title, {}).setdefault(season_num, []).append((item, parsed))
    return grouped


def show_tv_shows(ctx: AddonContext) -> None:
    """Display top-level TV show folders detected in the cloud."""
    if not ctx.pm_api_key:
        ctx.notify("Enter your Premiumize API key in Settings first.", is_error=True)
        xbmcplugin.endOfDirectory(ctx.handle, succeeded=False)
        return

    xbmcplugin.setContent(ctx.handle, ctx.view_tv)
    grouped = _group_tv_shows(ctx)

    for show_title in sorted(grouped.keys(), key=str.lower):
        meta = ctx.tmdb.lookup_tv(show_title) if ctx.tmdb.enabled else {}
        display_title = meta.get("title") or show_title
        ep_count = sum(len(eps) for eps in grouped[show_title].values())
        li = xbmcgui.ListItem(label=display_title, offscreen=True)
        apply_video_info(
            li,
            {
                "title": display_title,
                "tvshowtitle": display_title,
                "year": meta.get("year") or 0,
                "plot": meta.get("plot") or f"{ep_count} episode(s) in cloud.",
                "rating": meta.get("rating") or 0.0,
                "media_type": "tvshow",
            },
        )
        _apply_art(li, ctx, poster=meta.get("poster", ""), fanart=meta.get("fanart", ""))
        _add_public_search_context(
            ctx, li, "tvshow", display_title, year=meta.get("year") or 0
        )
        url = ctx.build_url(mode="tv_seasons", show=show_title)
        xbmcplugin.addDirectoryItem(ctx.handle, url, li, isFolder=True)

    xbmcplugin.endOfDirectory(ctx.handle, cacheToDisc=True)


def show_tv_seasons(ctx: AddonContext, show_title: str) -> None:
    """Display seasons for a selected TV show."""
    xbmcplugin.setContent(ctx.handle, "seasons")
    grouped = _group_tv_shows(ctx)
    seasons = grouped.get(show_title) or {}
    meta = ctx.tmdb.lookup_tv(show_title) if ctx.tmdb.enabled else {}

    for season_num in sorted(seasons.keys()):
        label = f"Season {season_num}" if season_num > 0 else "Specials"
        li = xbmcgui.ListItem(label=label, offscreen=True)
        apply_video_info(
            li,
            {
                "title": label,
                "tvshowtitle": meta.get("title") or show_title,
                "season": season_num,
                "plot": meta.get("plot") or f"{len(seasons[season_num])} episode(s)",
                "media_type": "season",
            },
        )
        _apply_art(li, ctx, poster=meta.get("poster", ""), fanart=meta.get("fanart", ""))
        url = ctx.build_url(mode="tv_episodes", show=show_title, season=season_num)
        xbmcplugin.addDirectoryItem(ctx.handle, url, li, isFolder=True)

    xbmcplugin.endOfDirectory(ctx.handle, cacheToDisc=True)


def show_tv_episodes(ctx: AddonContext, show_title: str, season_num: int) -> None:
    """Display playable episodes for a given TV show and season."""
    xbmcplugin.setContent(ctx.handle, "episodes")
    grouped = _group_tv_shows(ctx)
    episodes = (grouped.get(show_title) or {}).get(season_num) or []
    episodes.sort(key=lambda pair: int(pair[1].get("episode") or 0))
    meta = ctx.tmdb.lookup_tv(show_title) if ctx.tmdb.enabled else {}

    for item, parsed in episodes:
        _add_video_item(ctx, item, parsed, meta)

    xbmcplugin.endOfDirectory(ctx.handle, cacheToDisc=True)


def show_search(ctx: AddonContext, query: str = "") -> None:
    """Search user's Premiumize cloud files using the official /folder/search endpoint."""
    if not ctx.pm_api_key:
        ctx.notify("Enter your Premiumize API key in Settings first.", is_error=True)
        xbmcplugin.endOfDirectory(ctx.handle, succeeded=False)
        return

    search_term = query.strip()
    if not search_term:
        kb = xbmc.Keyboard("", "Search Premiumize Cloud")
        kb.doModal()
        if not kb.isConfirmed():
            xbmcplugin.endOfDirectory(ctx.handle, succeeded=False)
            return
        search_term = kb.getText().strip()
        if not search_term:
            xbmcplugin.endOfDirectory(ctx.handle, succeeded=False)
            return

    try:
        results = ctx.pm.search_folder(search_term)
    except PremiumizeAPIError as exc:
        ctx.notify(str(exc), is_error=True)
        xbmcplugin.endOfDirectory(ctx.handle, succeeded=False)
        return

    xbmcplugin.setContent(ctx.handle, ctx.view_files)
    videos = [item for item in results if _is_video_item(item)]
    if not videos:
        ctx.notify(f"No video matches found for '{search_term}'.")

    for item in sorted(videos, key=lambda x: str(x.get("name") or "").lower()):
        parsed = parse_filename(str(item.get("name") or ""))
        meta: Dict[str, Any] = {}
        if ctx.tmdb.enabled:
            if parsed["media_type"] == "episode":
                meta = ctx.tmdb.lookup_tv(parsed.get("tvshowtitle", ""))
            else:
                meta = ctx.tmdb.lookup_movie(parsed.get("title", ""), parsed.get("year", 0))
        _add_video_item(ctx, item, parsed, meta)

    xbmcplugin.endOfDirectory(ctx.handle, cacheToDisc=False)


def play_item(ctx: AddonContext, item_id: str) -> None:
    """Resolve fresh direct stream link from /item/details and hand off to Kodi player."""
    try:
        details = ctx.pm.get_item_details(item_id)
    except PremiumizeAPIError as exc:
        ctx.notify(str(exc), is_error=True)
        xbmcplugin.setResolvedUrl(ctx.handle, False, xbmcgui.ListItem())
        return

    stream_url = ctx.pm.resolve_stream_url(
        details, prefer_stream_link=ctx.prefer_stream_link
    )
    if not stream_url:
        ctx.notify("No playable stream URL returned for this file.", is_error=True)
        xbmcplugin.setResolvedUrl(ctx.handle, False, xbmcgui.ListItem())
        return

    play_li = xbmcgui.ListItem(path=stream_url)
    name = str(details.get("name") or "")
    if name:
        parsed = parse_filename(name)
        apply_video_info(
            play_li,
            {
                "title": parsed.get("title") or name,
                "year": parsed.get("year") or 0,
                "media_type": parsed.get("media_type") or "video",
            },
        )
    xbmcplugin.setResolvedUrl(ctx.handle, True, play_li)


def show_account_status(ctx: AddonContext) -> None:
    """Display Premiumize account health and quota details in a Kodi dialog."""
    if not ctx.pm_api_key:
        ctx.notify("Enter your Premiumize API key in Settings first.", is_error=True)
        ctx.addon.openSettings()
        return

    try:
        info = ctx.pm.get_account_info()
    except PremiumizeAPIError as exc:
        ctx.notify(str(exc), is_error=True)
        return

    customer_id = info.get("customer_id", "N/A")
    premium_until = info.get("premium_until")
    if premium_until:
        try:
            expiry = datetime.datetime.fromtimestamp(int(premium_until)).strftime(
                "%Y-%m-%d %H:%M"
            )
        except (ValueError, TypeError, OSError):
            expiry = str(premium_until)
    else:
        expiry = "Inactive / Free"

    space_used = _format_size(info.get("space_used")) or "0 B"
    limit_used = info.get("limit_used")
    fair_use = f"{float(limit_used) * 100:.1f}%" if limit_used is not None else "N/A"
    tmdb_status = "Enabled" if ctx.tmdb.enabled else "Not configured (optional)"

    lines = [
        f"Customer ID: {customer_id}",
        f"Premium Until: {expiry}",
        f"Cloud Space Used: {space_used}",
        f"Fair-Use Points Used: {fair_use}",
        f"Cache TTL: {ctx.cache_ttl_minutes} min",
        f"TMDB Metadata: {tmdb_status}",
    ]
    xbmcgui.Dialog().ok("PMCloud Account Status", "\n".join(lines))



def _is_addon_installed(addon_id: str) -> bool:
    try:
        xbmcaddon.Addon(addon_id)
        return True
    except Exception:
        return False


def configure_public_scrapers(ctx: AddonContext) -> None:
    """Check the external CocoScrapers module and open Umbrella's settings."""
    if not ctx.public_scraping_enabled:
        ctx.notify("Public source search is disabled in PMCloud settings.")
        return

    module_id = ctx.public_scraper_module_id
    if not re.fullmatch(r"[A-Za-z0-9._-]+", module_id):
        xbmcgui.Dialog().ok("Invalid scraper module ID", "Check Public Sources settings.")
        return

    if not _is_addon_installed(module_id):
        message = (
            f"The configured scraper module is not installed. First add its repository source "
            f"{ctx.public_scraper_repository_url} in Kodi File Manager, install its "
            f"repository ZIP, then return here and choose Install."
        )
        if xbmcgui.Dialog().yesno("Public scraper module missing", message, "Install module"):
            xbmc.executebuiltin(f"InstallAddon({module_id})")
        return

    try:
        umbrella = xbmcaddon.Addon("plugin.video.umbrella")
    except Exception:
        xbmcgui.Dialog().ok(
            "Umbrella is not installed",
            "Install Umbrella from https://umbrellaplug.github.io, then return here."
        )
        return

    xbmcgui.Dialog().ok(
        "Scraper module detected",
        "In Umbrella settings, open Providers, enable External Providers, and select "
        "the installed scraper module. Provider-specific options remain configurable "
        "in that module's settings."
    )
    umbrella.openSettings()


def search_public_sources(ctx: AddonContext) -> None:
    """Delegate public source discovery to Umbrella and its configured provider."""
    if not ctx.public_scraping_enabled:
        ctx.notify("Public source search is disabled in PMCloud settings.")
        return
    if not _is_addon_installed(ctx.public_scraper_module_id):
        configure_public_scrapers(ctx)
        return
    if not _is_addon_installed("plugin.video.umbrella"):
        xbmcgui.Dialog().ok(
            "Umbrella is not installed",
            "Install Umbrella from https://umbrellaplug.github.io, then try again."
        )
        return
    xbmc.executebuiltin("RunAddon(plugin.video.umbrella)")


def search_public_title(
    ctx: AddonContext,
    media_type: str,
    title: str = "",
    year: Any = 0,
) -> None:
    """Pass a selected or entered title to Umbrella's native search route."""
    if not ctx.public_scraping_enabled:
        ctx.notify("Public source search is disabled in PMCloud settings.")
        return

    normalized_type = media_type.lower().strip()
    if normalized_type not in ("movie", "tvshow"):
        xbmcgui.Dialog().ok("Unsupported search type", "Choose Movie or TV Show.")
        return

    search_title = title.strip()
    if not search_title:
        prompt = "Search Umbrella for a movie" if normalized_type == "movie" else "Search Umbrella for a TV show"
        keyboard = xbmc.Keyboard("", prompt)
        keyboard.doModal()
        if not keyboard.isConfirmed():
            return
        search_title = keyboard.getText().strip()
    if not search_title:
        return

    if not _is_addon_installed("plugin.video.umbrella"):
        xbmcgui.Dialog().ok(
            "Umbrella is not installed",
            "Install Umbrella from https://umbrellaplug.github.io, then try again.",
        )
        return
    if not _is_addon_installed(ctx.public_scraper_module_id):
        configure_public_scrapers(ctx)
        return

    action = (
        ctx.public_movie_search_action
        if normalized_type == "movie"
        else ctx.public_tv_search_action
    )
    if not re.fullmatch(r"[A-Za-z0-9_]+", action):
        xbmcgui.Dialog().ok(
            "Invalid Umbrella search action",
            "Check the Movie search action / TV search action value in PMCloud settings.",
        )
        return

    query_title = search_title
    if ctx.public_search_include_year and year:
        try:
            parsed_year = int(year)
        except (TypeError, ValueError):
            parsed_year = 0
        if parsed_year > 0 and str(parsed_year) not in search_title:
            query_title = f"{search_title} ({parsed_year})"

    umbrella_url = "plugin://plugin.video.umbrella/?" + urllib.parse.urlencode(
        {"action": action, "name": query_title}
    )
    xbmc.executebuiltin(f"Container.Update({umbrella_url})")


def dispatch(handle: int, paramstring: str) -> None:
    """Route incoming Kodi plugin:// URL calls."""
    ctx = AddonContext(handle)
    params = dict(urllib.parse.parse_qsl(paramstring.lstrip("?")))
    mode = params.get("mode", "")

    if mode == "":
        show_root_menu(ctx)
    elif mode == "browse":
        show_folder(ctx, folder_id=params.get("folder_id", ""))
    elif mode == "movies":
        show_movies(ctx)
    elif mode == "tvshows":
        show_tv_shows(ctx)
    elif mode == "tv_seasons":
        show_tv_seasons(ctx, show_title=params.get("show", ""))
    elif mode == "tv_episodes":
        season_raw = params.get("season", "0")
        season_num = int(season_raw) if season_raw.isdigit() else 0
        show_tv_episodes(ctx, show_title=params.get("show", ""), season_num=season_num)
    elif mode == "search":
        show_search(ctx, query=params.get("q", ""))
    elif mode == "play":
        play_item(ctx, item_id=params.get("item_id", ""))
    elif mode == "umbrella":
        if _is_addon_installed("plugin.video.umbrella"):
            xbmc.executebuiltin("RunAddon(plugin.video.umbrella)")
        else:
            xbmcgui.Dialog().ok(
                "Umbrella is not installed",
                "Install Umbrella from https://umbrellaplug.github.io, then try again."
            )
    elif mode == "public_scrape":
        search_public_sources(ctx)
    elif mode == "public_title_search":
        search_public_title(
            ctx,
            media_type=params.get("media_type", ""),
            title=params.get("title", ""),
            year=params.get("year", 0),
        )
    elif mode == "public_scraper_settings":
        configure_public_scrapers(ctx)
    elif mode == "account":
        show_account_status(ctx)
    elif mode == "settings":
        ctx.addon.openSettings()
    elif mode == "clear_cache":
        ctx.cache.clear_all()
        ctx.notify("Local SQLite cache cleared.")
    else:
        show_root_menu(ctx)
