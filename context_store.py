"""Persistent conversation store with summary DAG for long-term context recall.

Stores all conversation messages and summaries in SQLite so nothing is lost
even after compression or session end. Inspired by lossless-claw's architecture.

Features:
- All messages persisted with role, content, token count, timestamps
- Summary DAG: leaf summaries (msg→summary) and condensed summaries (summary→summary)
- Full-text search via FTS5 (with LIKE fallback for CJK)
- Cross-session and within-session search
- Large file externalization

Database location: ~/.hermes/context-store.db
"""

import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Default database path
DEFAULT_DB_PATH = os.path.join(os.path.expanduser("~"), ".hermes", "context-store.db")

# FTS5 availability flag (set during init)
_FTS5_AVAILABLE = True


def _get_db_path() -> str:
    """Get the database path, respecting HERMES_HOME env var."""
    hermes_home = os.environ.get("HERMES_HOME", os.path.join(os.path.expanduser("~"), ".hermes"))
    return os.path.join(hermes_home, "context-store.db")


def _ensure_db_dir(db_path: str) -> None:
    """Ensure the database directory exists."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)


def _detect_cjk(text: str) -> bool:
    """Check if text contains CJK characters."""
    for ch in text:
        cp = ord(ch)
        if (0x2E80 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF or
                0xF900 <= cp <= 0xFAFF or 0xAC00 <= cp <= 0xD7AF or
                0x3040 <= cp <= 0x309F or 0x30A0 <= cp <= 0x30FF or
                0xFF00 <= cp <= 0xFFEF or 0x3000 <= cp <= 0x303F):
            return True
    return False


def _sanitize_fts5_query(query: str) -> str:
    """Sanitize a query string for FTS5 to prevent syntax errors."""
    # Remove FTS5 special characters
    sanitized = re.sub(r'[^\w\s\u4e00-\u9fff\u3400-\u4dbf\u3040-\u30ff]', ' ', query)
    # Collapse whitespace
    sanitized = re.sub(r'\s+', ' ', sanitized).strip()
    if not sanitized:
        return '""'
    # Wrap individual terms in quotes for safety
    terms = sanitized.split()
    return ' '.join(f'"{t}"' for t in terms if t)


class ContextStore:
    """SQLite-backed persistent conversation and summary store.

    Thread-safe: uses a threading lock per instance for write serialization.
    Each conversation is keyed by a session_id string.
    """

    def __init__(self, db_path: Optional[str] = None):
        self._db_path = db_path or _get_db_path()
        _ensure_db_dir(self._db_path)
        self._lock = threading.Lock()
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        """Get or create the database connection."""
        if self._conn is None:
            self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.execute("PRAGMA synchronous=NORMAL")
        return self._conn

    def _init_db(self) -> None:
        """Initialize database schema."""
        global _FTS5_AVAILABLE
        conn = self._get_conn()

        conn.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                conversation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL UNIQUE,
                title TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_conv_session ON conversations(session_id);

            CREATE TABLE IF NOT EXISTS messages (
                message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
                seq INTEGER NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('system', 'user', 'assistant', 'tool')),
                content TEXT NOT NULL,
                tool_call_id TEXT,
                token_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (conversation_id, seq)
            );

            CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id);
            CREATE INDEX IF NOT EXISTS idx_msg_seq ON messages(conversation_id, seq);

            CREATE TABLE IF NOT EXISTS summaries (
                summary_id TEXT PRIMARY KEY,
                conversation_id INTEGER NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
                kind TEXT NOT NULL CHECK (kind IN ('leaf', 'condensed')),
                depth INTEGER NOT NULL DEFAULT 0,
                content TEXT NOT NULL,
                token_count INTEGER NOT NULL DEFAULT 0,
                source_message_count INTEGER NOT NULL DEFAULT 0,
                earliest_at TEXT,
                latest_at TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_sum_conv ON summaries(conversation_id);
            CREATE INDEX IF NOT EXISTS idx_sum_depth ON summaries(depth);

            CREATE TABLE IF NOT EXISTS summary_sources (
                summary_id TEXT NOT NULL REFERENCES summaries(summary_id) ON DELETE CASCADE,
                source_type TEXT NOT NULL CHECK (source_type IN ('message', 'summary')),
                source_id TEXT NOT NULL,
                ordinal INTEGER NOT NULL,
                PRIMARY KEY (summary_id, source_type, source_id)
            );

            CREATE INDEX IF NOT EXISTS idx_src_summary ON summary_sources(summary_id);

            CREATE TABLE IF NOT EXISTS context_items (
                conversation_id INTEGER NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
                ordinal INTEGER NOT NULL,
                item_type TEXT NOT NULL CHECK (item_type IN ('message', 'summary')),
                item_id TEXT NOT NULL,
                PRIMARY KEY (conversation_id, ordinal)
            );

            CREATE INDEX IF NOT EXISTS idx_ci_conv ON context_items(conversation_id);

            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)

        # Try to create FTS5 virtual table
        try:
            conn.executescript("""
                CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                    content,
                    content='messages',
                    content_rowid='message_id',
                    tokenize='unicode61'
                );

                CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
                    INSERT INTO messages_fts(rowid, content) VALUES (new.message_id, new.content);
                END;

                CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
                    INSERT INTO messages_fts(messages_fts, rowid, content)
                    VALUES ('delete', old.message_id, old.content);
                END;

                CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
                    INSERT INTO messages_fts(messages_fts, rowid, content)
                    VALUES ('delete', old.message_id, old.content);
                    INSERT INTO messages_fts(rowid, content) VALUES (new.message_id, new.content);
                END;

                CREATE VIRTUAL TABLE IF NOT EXISTS summaries_fts USING fts5(
                    content,
                    content='summaries',
                    content_rowid='rowid',
                    tokenize='unicode61'
                );

                CREATE TRIGGER IF NOT EXISTS summaries_ai AFTER INSERT ON summaries BEGIN
                    INSERT INTO summaries_fts(rowid, content)
                    VALUES (new.rowid, new.content);
                END;

                CREATE TRIGGER IF NOT EXISTS summaries_ad AFTER DELETE ON summaries BEGIN
                    INSERT INTO summaries_fts(summaries_fts, rowid, content)
                    VALUES ('delete', old.rowid, old.content);
                END;
            """)
            _FTS5_AVAILABLE = True
        except sqlite3.OperationalError:
            _FTS5_AVAILABLE = False
            logger.warning("FTS5 not available, falling back to LIKE search")

        conn.commit()

    @contextmanager
    def _transaction(self):
        """Context manager for database transactions."""
        conn = self._get_conn()
        with self._lock:
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    # ── Conversation Management ─────────────────────────────────────────

    def get_or_create_conversation(self, session_id: str, title: str = None) -> int:
        """Get existing conversation or create new one. Returns conversation_id."""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT conversation_id FROM conversations WHERE session_id = ?",
            (session_id,)
        ).fetchone()
        if row:
            return row["conversation_id"]

        with self._transaction() as txn:
            cursor = txn.execute(
                "INSERT INTO conversations (session_id, title) VALUES (?, ?)",
                (session_id, title)
            )
            return cursor.lastrowid

    def get_conversation_id(self, session_id: str) -> Optional[int]:
        """Get conversation_id for a session, or None if not found."""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT conversation_id FROM conversations WHERE session_id = ?",
            (session_id,)
        ).fetchone()
        return row["conversation_id"] if row else None

    def list_conversations(self, limit: int = 50) -> List[Dict[str, Any]]:
        """List recent conversations."""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT c.conversation_id, c.session_id, c.title, c.created_at, c.updated_at,
                      COUNT(m.message_id) as message_count
               FROM conversations c
               LEFT JOIN messages m ON c.conversation_id = m.conversation_id
               GROUP BY c.conversation_id
               ORDER BY c.updated_at DESC
               LIMIT ?""",
            (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Message Management ──────────────────────────────────────────────

    def store_message(
        self,
        conversation_id: int,
        seq: int,
        role: str,
        content: str,
        tool_call_id: str = None,
        token_count: int = 0,
    ) -> int:
        """Store a message. Returns message_id. Ignores duplicates (same conv_id + seq)."""
        with self._transaction() as txn:
            # Check for duplicate
            existing = txn.execute(
                "SELECT message_id FROM messages WHERE conversation_id = ? AND seq = ?",
                (conversation_id, seq)
            ).fetchone()
            if existing:
                return existing["message_id"]

            cursor = txn.execute(
                """INSERT INTO messages (conversation_id, seq, role, content, tool_call_id, token_count)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (conversation_id, seq, role, content, tool_call_id, token_count)
            )
            # Update conversation timestamp
            txn.execute(
                "UPDATE conversations SET updated_at = datetime('now') WHERE conversation_id = ?",
                (conversation_id,)
            )
            return cursor.lastrowid

    def get_messages(
        self,
        conversation_id: int,
        since_seq: int = 0,
        limit: int = None,
    ) -> List[Dict[str, Any]]:
        """Get messages from a conversation, ordered by seq."""
        conn = self._get_conn()
        query = """SELECT message_id, conversation_id, seq, role, content,
                          tool_call_id, token_count, created_at
                   FROM messages
                   WHERE conversation_id = ? AND seq > ?
                   ORDER BY seq"""
        params: list = [conversation_id, since_seq]
        if limit:
            query += " LIMIT ?"
            params.append(limit)
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_message_count(self, conversation_id: int) -> int:
        """Get total message count for a conversation."""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT COUNT(*) as cnt FROM messages WHERE conversation_id = ?",
            (conversation_id,)
        ).fetchone()
        return row["cnt"] if row else 0

    def get_max_seq(self, conversation_id: int) -> int:
        """Get the maximum seq number for a conversation."""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT MAX(seq) as max_seq FROM messages WHERE conversation_id = ?",
            (conversation_id,)
        ).fetchone()
        return row["max_seq"] or 0

    def store_messages_batch(
        self,
        conversation_id: int,
        messages: List[Dict[str, Any]],
        start_seq: int = None,
    ) -> int:
        """Store multiple messages at once. Returns count of new messages stored.

        Each message dict should have: role, content, and optionally tool_call_id, token_count.
        If start_seq is None, auto-continues from max_seq.
        """
        if start_seq is None:
            start_seq = self.get_max_seq(conversation_id)

        stored = 0
        with self._transaction() as txn:
            for i, msg in enumerate(messages):
                seq = start_seq + i + 1
                role = msg.get("role", "user")
                content = msg.get("content") or ""
                tool_call_id = msg.get("tool_call_id")

                # Handle tool_calls in assistant messages
                if role == "assistant" and msg.get("tool_calls"):
                    tc_data = json.dumps(msg["tool_calls"], ensure_ascii=False)
                    content = content + "\n[TOOL_CALLS]" + tc_data

                # Compute token count
                from agent.model_metadata import estimate_tokens_rough
                tc = estimate_tokens_rough(content)

                # Check for duplicate
                existing = txn.execute(
                    "SELECT message_id FROM messages WHERE conversation_id = ? AND seq = ?",
                    (conversation_id, seq)
                ).fetchone()
                if existing:
                    continue

                txn.execute(
                    """INSERT INTO messages (conversation_id, seq, role, content, tool_call_id, token_count)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (conversation_id, seq, role, content, tool_call_id, tc)
                )
                stored += 1

            # Update conversation timestamp
            if stored > 0:
                txn.execute(
                    "UPDATE conversations SET updated_at = datetime('now') WHERE conversation_id = ?",
                    (conversation_id,)
                )

        return stored

    # ── Summary Management ──────────────────────────────────────────────

    def store_summary(
        self,
        conversation_id: int,
        summary_id: str,
        kind: str,
        depth: int,
        content: str,
        token_count: int = 0,
        source_message_count: int = 0,
        source_ids: List[Tuple[str, str]] = None,  # [(source_type, source_id), ...]
        earliest_at: str = None,
        latest_at: str = None,
    ) -> None:
        """Store a summary node. source_ids: list of (type, id) for message or summary sources."""
        with self._transaction() as txn:
            txn.execute(
                """INSERT OR REPLACE INTO summaries
                   (summary_id, conversation_id, kind, depth, content, token_count,
                    source_message_count, earliest_at, latest_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (summary_id, conversation_id, kind, depth, content, token_count,
                 source_message_count, earliest_at, latest_at)
            )
            # Store source links
            if source_ids:
                txn.execute(
                    "DELETE FROM summary_sources WHERE summary_id = ?",
                    (summary_id,)
                )
                for ordinal, (stype, sid) in enumerate(source_ids):
                    txn.execute(
                        """INSERT INTO summary_sources (summary_id, source_type, source_id, ordinal)
                           VALUES (?, ?, ?, ?)""",
                        (summary_id, stype, sid, ordinal)
                    )

    def get_summary(self, summary_id: str) -> Optional[Dict[str, Any]]:
        """Get a summary by ID."""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM summaries WHERE summary_id = ?",
            (summary_id,)
        ).fetchone()
        if not row:
            return None
        result = dict(row)
        # Get source links
        sources = conn.execute(
            """SELECT source_type, source_id FROM summary_sources
               WHERE summary_id = ? ORDER BY ordinal""",
            (summary_id,)
        ).fetchall()
        result["sources"] = [(s["source_type"], s["source_id"]) for s in sources]
        return result

    def get_summaries(
        self,
        conversation_id: int,
        max_depth: int = None,
    ) -> List[Dict[str, Any]]:
        """Get summaries for a conversation, ordered by depth then creation time."""
        conn = self._get_conn()
        if max_depth is not None:
            rows = conn.execute(
                """SELECT * FROM summaries
                   WHERE conversation_id = ? AND depth <= ?
                   ORDER BY depth, created_at""",
                (conversation_id, max_depth)
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT * FROM summaries
                   WHERE conversation_id = ?
                   ORDER BY depth, created_at""",
                (conversation_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ── Context Items (ordered context list) ────────────────────────────

    def rebuild_context_items(
        self,
        conversation_id: int,
        items: List[Tuple[str, str]],  # [(item_type, item_id), ...]
    ) -> None:
        """Rebuild the ordered context items list for a conversation."""
        with self._transaction() as txn:
            txn.execute(
                "DELETE FROM context_items WHERE conversation_id = ?",
                (conversation_id,)
            )
            for ordinal, (itype, iid) in enumerate(items):
                txn.execute(
                    """INSERT INTO context_items (conversation_id, ordinal, item_type, item_id)
                       VALUES (?, ?, ?, ?)""",
                    (conversation_id, ordinal, itype, iid)
                )

    def get_context_items(self, conversation_id: int) -> List[Dict[str, Any]]:
        """Get ordered context items for a conversation."""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT ordinal, item_type, item_id FROM context_items
               WHERE conversation_id = ? ORDER BY ordinal""",
            (conversation_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Search ──────────────────────────────────────────────────────────

    def search_messages(
        self,
        query: str,
        conversation_id: int = None,
        scope: str = "both",  # "messages", "summaries", "both"
        limit: int = 50,
        since: str = None,
        before: str = None,
    ) -> List[Dict[str, Any]]:
        """Search messages and/or summaries by keyword.

        Uses FTS5 when available, falls back to LIKE for CJK and when FTS5 unavailable.
        """
        results = []
        conn = self._get_conn()

        if scope in ("messages", "both"):
            results.extend(
                self._search_messages_fts(conn, query, conversation_id, limit, since, before)
            )

        if scope in ("summaries", "both"):
            results.extend(
                self._search_summaries_fts(conn, query, conversation_id, limit, since, before)
            )

        # Sort by relevance (rank) and limit
        results.sort(key=lambda r: r.get("rank", 0))
        return results[:limit]

    def _search_messages_fts(
        self,
        conn: sqlite3.Connection,
        query: str,
        conversation_id: int = None,
        limit: int = 50,
        since: str = None,
        before: str = None,
    ) -> List[Dict[str, Any]]:
        """Search messages. Uses FTS5 + LIKE combined for best recall."""
        results = []
        seen_ids = set()

        # Always do LIKE search first (reliable for CJK)
        like_pattern = f"%{query}%"
        sql = """
            SELECT message_id, conversation_id, role, content, created_at
            FROM messages WHERE content LIKE ?
        """
        params: list = [like_pattern]
        if conversation_id is not None:
            sql += " AND conversation_id = ?"
            params.append(conversation_id)
        if since:
            sql += " AND created_at >= ?"
            params.append(since)
        if before:
            sql += " AND created_at < ?"
            params.append(before)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(sql, params).fetchall()
        for row in rows:
            mid = row["message_id"]
            seen_ids.add(mid)
            results.append({
                "type": "message",
                "id": f"msg#{mid}",
                "message_id": mid,
                "conversation_id": row["conversation_id"],
                "role": row["role"],
                "snippet": self._truncate_snippet(row["content"]),
                "created_at": row["created_at"],
                "rank": 0,
            })

        # Also try FTS5 for additional results (better ranking for pure ASCII)
        if _FTS5_AVAILABLE and not _detect_cjk(query):
            try:
                sanitized = _sanitize_fts5_query(query)
                fts_sql = """
                    SELECT m.message_id, m.conversation_id, m.role, m.content,
                           m.created_at, rank
                    FROM messages_fts fts
                    JOIN messages m ON m.message_id = fts.rowid
                    WHERE messages_fts MATCH ?
                """
                fts_params: list = [sanitized]
                if conversation_id is not None:
                    fts_sql += " AND m.conversation_id = ?"
                    fts_params.append(conversation_id)
                if since:
                    fts_sql += " AND m.created_at >= ?"
                    fts_params.append(since)
                if before:
                    fts_sql += " AND m.created_at < ?"
                    fts_params.append(before)
                fts_sql += " ORDER BY rank LIMIT ?"
                fts_params.append(limit)

                fts_rows = conn.execute(fts_sql, fts_params).fetchall()
                for row in fts_rows:
                    mid = row["message_id"]
                    if mid not in seen_ids:
                        seen_ids.add(mid)
                        results.append({
                            "type": "message",
                            "id": f"msg#{mid}",
                            "message_id": mid,
                            "conversation_id": row["conversation_id"],
                            "role": row["role"],
                            "snippet": self._truncate_snippet(row["content"]),
                            "created_at": row["created_at"],
                            "rank": row["rank"],
                        })
            except sqlite3.OperationalError:
                pass

        return results

    def _search_summaries_fts(
        self,
        conn: sqlite3.Connection,
        query: str,
        conversation_id: int = None,
        limit: int = 50,
        since: str = None,
        before: str = None,
    ) -> List[Dict[str, Any]]:
        """Search summaries using FTS5 or LIKE fallback."""
        results = []

        if _FTS5_AVAILABLE and not _detect_cjk(query):
            try:
                sanitized = _sanitize_fts5_query(query)
                sql = """
                    SELECT s.summary_id, s.conversation_id, s.kind, s.depth,
                           s.content, s.token_count, s.created_at, rank
                    FROM summaries_fts fts
                    JOIN summaries s ON s.rowid = fts.rowid
                    WHERE summaries_fts MATCH ?
                """
                params: list = [sanitized]
                if conversation_id is not None:
                    sql += " AND s.conversation_id = ?"
                    params.append(conversation_id)
                if since:
                    sql += " AND s.created_at >= ?"
                    params.append(since)
                if before:
                    sql += " AND s.created_at < ?"
                    params.append(before)
                sql += " ORDER BY rank LIMIT ?"
                params.append(limit)

                rows = conn.execute(sql, params).fetchall()
                for row in rows:
                    results.append({
                        "type": "summary",
                        "id": row["summary_id"],
                        "summary_id": row["summary_id"],
                        "conversation_id": row["conversation_id"],
                        "kind": row["kind"],
                        "depth": row["depth"],
                        "snippet": self._truncate_snippet(row["content"]),
                        "token_count": row["token_count"],
                        "created_at": row["created_at"],
                        "rank": row["rank"],
                    })
                if results:
                    return results
            except sqlite3.OperationalError:
                pass

        # LIKE fallback
        like_pattern = f"%{query}%"
        sql = """
            SELECT summary_id, conversation_id, kind, depth, content, token_count, created_at
            FROM summaries
            WHERE content LIKE ?
        """
        params = [like_pattern]
        if conversation_id is not None:
            sql += " AND conversation_id = ?"
            params.append(conversation_id)
        if since:
            sql += " AND created_at >= ?"
            params.append(since)
        if before:
            sql += " AND created_at < ?"
            params.append(before)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(sql, params).fetchall()
        for row in rows:
            results.append({
                "type": "summary",
                "id": row["summary_id"],
                "summary_id": row["summary_id"],
                "conversation_id": row["conversation_id"],
                "kind": row["kind"],
                "depth": row["depth"],
                "snippet": self._truncate_snippet(row["content"]),
                "token_count": row["token_count"],
                "created_at": row["created_at"],
                "rank": 0,
            })
        return results

    @staticmethod
    def _truncate_snippet(content: str, max_len: int = 300) -> str:
        """Truncate content to a snippet, collapsing whitespace."""
        single_line = content.replace("\n", " ").strip()
        if len(single_line) <= max_len:
            return single_line
        return single_line[:max_len - 3] + "..."

    # ── Statistics ──────────────────────────────────────────────────────

    def get_stats(self, conversation_id: int = None) -> Dict[str, Any]:
        """Get store statistics."""
        conn = self._get_conn()
        if conversation_id:
            msg_count = conn.execute(
                "SELECT COUNT(*) as c FROM messages WHERE conversation_id = ?",
                (conversation_id,)
            ).fetchone()["c"]
            sum_count = conn.execute(
                "SELECT COUNT(*) as c FROM summaries WHERE conversation_id = ?",
                (conversation_id,)
            ).fetchone()["c"]
            total_tokens = conn.execute(
                "SELECT COALESCE(SUM(token_count), 0) as t FROM messages WHERE conversation_id = ?",
                (conversation_id,)
            ).fetchone()["t"]
            return {
                "conversation_id": conversation_id,
                "message_count": msg_count,
                "summary_count": sum_count,
                "total_message_tokens": total_tokens,
            }
        else:
            conv_count = conn.execute("SELECT COUNT(*) as c FROM conversations").fetchone()["c"]
            msg_count = conn.execute("SELECT COUNT(*) as c FROM messages").fetchone()["c"]
            sum_count = conn.execute("SELECT COUNT(*) as c FROM summaries").fetchone()["c"]
            return {
                "conversation_count": conv_count,
                "message_count": msg_count,
                "summary_count": sum_count,
            }

    # ── Maintenance ─────────────────────────────────────────────────────

    def vacuum(self) -> None:
        """Vacuum the database to reclaim space."""
        conn = self._get_conn()
        conn.execute("VACUUM")

    def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None


# ── Singleton ───────────────────────────────────────────────────────────────

_store_instance: Optional[ContextStore] = None
_store_lock = threading.Lock()


def get_store(db_path: str = None) -> ContextStore:
    """Get the singleton ContextStore instance."""
    global _store_instance
    if _store_instance is None:
        with _store_lock:
            if _store_instance is None:
                _store_instance = ContextStore(db_path)
    return _store_instance
