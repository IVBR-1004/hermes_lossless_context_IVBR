"""
Conversation Store - SQLite-based persistent conversation storage.

Inspired by lossless-claw-enhanced's architecture for durable conversation
history with full-text search and DAG-based summarization support.
"""

import sqlite3
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, asdict
import threading

@dataclass
class Message:
    """Represents a single message in a conversation."""
    id: Optional[int] = None
    session_id: str = ""
    role: str = "user"  # user, assistant, system, tool
    content: str = ""
    timestamp: float = 0.0
    tokens: int = 0
    metadata: Optional[Dict[str, Any]] = None
    parent_id: Optional[int] = None  # For DAG structure
    
    def __post_init__(self):
        if self.timestamp == 0.0:
            self.timestamp = time.time()
        if self.metadata is None:
            self.metadata = {}

@dataclass
class Summary:
    """Represents a summary node in the DAG."""
    id: Optional[int] = None
    session_id: str = ""
    depth: int = 0  # 0=leaf, 1+=condensed
    content: str = ""
    tokens: int = 0
    created_at: float = 0.0
    message_ids: Optional[List[int]] = None  # Source message IDs
    metadata: Optional[Dict[str, Any]] = None
    
    def __post_init__(self):
        if self.created_at == 0.0:
            self.created_at = time.time()
        if self.message_ids is None:
            self.message_ids = []
        if self.metadata is None:
            self.metadata = {}

class ConversationStore:
    """SQLite-based conversation storage with full-text search."""
    
    def __init__(self, db_path: str = "~/.hermes/conversations.db"):
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._init_db()
    
    def _get_conn(self) -> sqlite3.Connection:
        """Get thread-local database connection."""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(str(self.db_path))
            self._local.conn.row_factory = sqlite3.Row
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA foreign_keys=ON")
        return self._local.conn
    
    def _init_db(self):
        """Initialize database schema."""
        conn = self._get_conn()
        
        # Messages table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp REAL NOT NULL,
                tokens INTEGER DEFAULT 0,
                metadata TEXT DEFAULT '{}',
                parent_id INTEGER REFERENCES messages(id),
                created_at REAL DEFAULT (unixepoch())
            )
        """)
        
        # Summaries table (DAG structure)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                depth INTEGER DEFAULT 0,
                content TEXT NOT NULL,
                tokens INTEGER DEFAULT 0,
                created_at REAL DEFAULT (unixepoch()),
                message_ids TEXT DEFAULT '[]',
                metadata TEXT DEFAULT '{}'
            )
        """)
        
        # Summary-message relationships
        conn.execute("""
            CREATE TABLE IF NOT EXISTS summary_messages (
                summary_id INTEGER REFERENCES summaries(id),
                message_id INTEGER REFERENCES messages(id),
                PRIMARY KEY (summary_id, message_id)
            )
        """)
        
        # Large files (external storage)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS large_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                file_path TEXT NOT NULL,
                size INTEGER DEFAULT 0,
                summary TEXT,
                created_at REAL DEFAULT (unixepoch())
            )
        """)
        
        # Indexes for performance
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_summaries_session ON summaries(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_summaries_depth ON summaries(depth)")
        
        # Full-text search
        conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                content, 
                content=messages, 
                content_rowid=id,
                tokenize='unicode61'
            )
        """)
        
        # Triggers for FTS sync
        conn.executescript("""
            CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
                INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
            END;
            
            CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
                INSERT INTO messages_fts(messages_fts, rowid, content) VALUES('delete', old.id, old.content);
            END;
            
            CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
                INSERT INTO messages_fts(messages_fts, rowid, content) VALUES('delete', old.id, old.content);
                INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
            END;
        """)
        
        conn.commit()
    
    def add_message(self, message: Message) -> int:
        """Add a message to the store."""
        conn = self._get_conn()
        cursor = conn.execute("""
            INSERT INTO messages (session_id, role, content, timestamp, tokens, metadata, parent_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            message.session_id,
            message.role,
            message.content,
            message.timestamp,
            message.tokens,
            json.dumps(message.metadata),
            message.parent_id
        ))
        conn.commit()
        return cursor.lastrowid
    
    def get_messages(
        self, 
        session_id: str, 
        limit: int = 100,
        offset: int = 0,
        before_timestamp: Optional[float] = None
    ) -> List[Message]:
        """Retrieve messages for a session."""
        conn = self._get_conn()
        
        query = "SELECT * FROM messages WHERE session_id = ?"
        params = [session_id]
        
        if before_timestamp:
            query += " AND timestamp < ?"
            params.append(before_timestamp)
        
        query += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        rows = conn.execute(query, params).fetchall()
        
        messages = []
        for row in rows:
            messages.append(Message(
                id=row['id'],
                session_id=row['session_id'],
                role=row['role'],
                content=row['content'],
                timestamp=row['timestamp'],
                tokens=row['tokens'],
                metadata=json.loads(row['metadata']),
                parent_id=row['parent_id']
            ))
        
        return messages
    
    def search_messages(
        self, 
        query: str, 
        session_id: Optional[str] = None,
        limit: int = 50
    ) -> List[Tuple[Message, float]]:
        """Full-text search across messages."""
        conn = self._get_conn()
        
        if session_id:
            sql = """
                SELECT m.*, rank 
                FROM messages_fts fts
                JOIN messages m ON m.id = fts.rowid
                WHERE messages_fts MATCH ? AND m.session_id = ?
                ORDER BY rank
                LIMIT ?
            """
            rows = conn.execute(sql, (query, session_id, limit)).fetchall()
        else:
            sql = """
                SELECT m.*, rank 
                FROM messages_fts fts
                JOIN messages m ON m.id = fts.rowid
                WHERE messages_fts MATCH ?
                ORDER BY rank
                LIMIT ?
            """
            rows = conn.execute(sql, (query, limit)).fetchall()
        
        results = []
        for row in rows:
            msg = Message(
                id=row['id'],
                session_id=row['session_id'],
                role=row['role'],
                content=row['content'],
                timestamp=row['timestamp'],
                tokens=row['tokens'],
                metadata=json.loads(row['metadata']),
                parent_id=row['parent_id']
            )
            results.append((msg, row['rank']))
        
        return results
    
    def add_summary(self, summary: Summary) -> int:
        """Add a summary node to the DAG."""
        conn = self._get_conn()
        cursor = conn.execute("""
            INSERT INTO summaries (session_id, depth, content, tokens, created_at, message_ids, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            summary.session_id,
            summary.depth,
            summary.content,
            summary.tokens,
            summary.created_at,
            json.dumps(summary.message_ids),
            json.dumps(summary.metadata)
        ))
        
        summary_id = cursor.lastrowid
        
        # Link messages to summary
        for msg_id in summary.message_ids:
            conn.execute("""
                INSERT OR IGNORE INTO summary_messages (summary_id, message_id)
                VALUES (?, ?)
            """, (summary_id, msg_id))
        
        conn.commit()
        return summary_id
    
    def get_summaries(
        self, 
        session_id: str,
        depth: Optional[int] = None
    ) -> List[Summary]:
        """Retrieve summaries for a session."""
        conn = self._get_conn()
        
        if depth is not None:
            rows = conn.execute("""
                SELECT * FROM summaries 
                WHERE session_id = ? AND depth = ?
                ORDER BY created_at
            """, (session_id, depth)).fetchall()
        else:
            rows = conn.execute("""
                SELECT * FROM summaries 
                WHERE session_id = ?
                ORDER BY depth, created_at
            """, (session_id,)).fetchall()
        
        summaries = []
        for row in rows:
            summaries.append(Summary(
                id=row['id'],
                session_id=row['session_id'],
                depth=row['depth'],
                content=row['content'],
                tokens=row['tokens'],
                created_at=row['created_at'],
                message_ids=json.loads(row['message_ids']),
                metadata=json.loads(row['metadata'])
            ))
        
        return summaries
    
    def get_session_stats(self, session_id: str) -> Dict[str, Any]:
        """Get statistics for a session."""
        conn = self._get_conn()
        
        msg_count = conn.execute("""
            SELECT COUNT(*) FROM messages WHERE session_id = ?
        """, (session_id,)).fetchone()[0]
        
        total_tokens = conn.execute("""
            SELECT COALESCE(SUM(tokens), 0) FROM messages WHERE session_id = ?
        """, (session_id,)).fetchone()[0]
        
        summary_count = conn.execute("""
            SELECT COUNT(*) FROM summaries WHERE session_id = ?
        """, (session_id,)).fetchone()[0]
        
        time_range = conn.execute("""
            SELECT MIN(timestamp), MAX(timestamp) FROM messages WHERE session_id = ?
        """, (session_id,)).fetchone()
        
        return {
            'message_count': msg_count,
            'total_tokens': total_tokens,
            'summary_count': summary_count,
            'first_message': time_range[0],
            'last_message': time_range[1],
            'duration_hours': (time_range[1] - time_range[0]) / 3600 if time_range[0] else 0
        }
    
    def cleanup_old_sessions(self, days: int = 30):
        """Remove sessions older than specified days."""
        conn = self._get_conn()
        cutoff = time.time() - (days * 24 * 3600)
        
        # Get old session IDs
        old_sessions = conn.execute("""
            SELECT DISTINCT session_id FROM messages 
            WHERE timestamp < ?
        """, (cutoff,)).fetchall()
        
        for row in old_sessions:
            session_id = row[0]
            # Delete messages
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            # Delete summaries
            conn.execute("DELETE FROM summaries WHERE session_id = ?", (session_id,))
            # Delete large files
            conn.execute("DELETE FROM large_files WHERE session_id = ?", (session_id,))
        
        conn.commit()
        return len(old_sessions)

# Global instance
conversation_store = ConversationStore()
