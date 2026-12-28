"""Lightweight SQLite local cache for instant Firestick 4K navigation."""

import json
import os
import sqlite3
import time
from typing import Any, Optional


class SQLiteCache:
    """Thread-safe-enough short-lived SQLite JSON cache with configurable TTL."""

    def __init__(self, db_dir: str, default_ttl_minutes: int = 15) -> None:
        self.db_dir = db_dir
        os.makedirs(self.db_dir, exist_ok=True)
        self.db_path = os.path.join(self.db_dir, "pmcloud_cache.db")
        self.default_ttl_seconds = max(60, int(default_ttl_minutes) * 60)
        self._init_db()

    def _connect(self, autocommit: bool = False) -> sqlite3.Connection:
        isolation = None if autocommit else ""
        conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=isolation)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cache (
                    cache_key TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    expires_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cache_expires ON cache (expires_at)"
            )

    def get(self, key: str) -> Optional[Any]:
        """Return cached Python object if present and not expired, else None."""
        now = int(time.time())
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT payload, expires_at FROM cache WHERE cache_key = ?",
                    (key,),
                ).fetchone()
                if not row:
                    return None
                payload, expires_at = row
                if expires_at <= now:
                    conn.execute("DELETE FROM cache WHERE cache_key = ?", (key,))
                    return None
                return json.loads(payload)
        except (sqlite3.Error, ValueError):
            return None

    def set(
        self, key: str, value: Any, ttl_seconds: Optional[int] = None
    ) -> None:
        """Store JSON-serializable object under key until expiration."""
        ttl = self.default_ttl_seconds if ttl_seconds is None else max(30, int(ttl_seconds))
        expires_at = int(time.time()) + ttl
        try:
            payload = json.dumps(value, separators=(",", ":"))
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO cache (cache_key, payload, expires_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(cache_key) DO UPDATE SET
                        payload = excluded.payload,
                        expires_at = excluded.expires_at
                    """,
                    (key, payload, expires_at),
                )
        except (sqlite3.Error, TypeError, ValueError):
            return

    def delete(self, key: str) -> None:
        """Remove a single cached entry."""
        try:
            with self._connect() as conn:
                conn.execute("DELETE FROM cache WHERE cache_key = ?", (key,))
        except sqlite3.Error:
            return

    def prune_expired(self) -> int:
        """Delete expired entries and return how many were removed."""
        now = int(time.time())
        try:
            with self._connect() as conn:
                cursor = conn.execute(
                    "DELETE FROM cache WHERE expires_at <= ?", (now,)
                )
                return cursor.rowcount or 0
        except sqlite3.Error:
            return 0

    def clear_all(self) -> None:
        """Wipe all cached entries and reclaim space outside a transaction."""
        try:
            conn = self._connect(autocommit=True)
            try:
                conn.execute("DELETE FROM cache")
                conn.execute("VACUUM")
            finally:
                conn.close()
        except sqlite3.Error:
            return
