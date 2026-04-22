"""
Large File Externalization - Store large files outside the context.

Implements lossless-claw's large file handling:
- Automatic detection of large content
- File content stored on disk, not in context
- Summary/exploration metadata stored in database
- Lazy loading when needed
"""

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass

from agent.context_store import ContextStore

@dataclass
class LargeFileMetadata:
    """Metadata for an externalized large file."""
    file_id: str
    conversation_id: int
    session_id: str
    original_name: str
    file_path: str
    content_hash: str
    size_bytes: int
    token_count: int
    mime_type: str
    summary: str
    created_at: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'file_id': self.file_id,
            'conversation_id': self.conversation_id,
            'session_id': self.session_id,
            'original_name': self.original_name,
            'file_path': self.file_path,
            'content_hash': self.content_hash,
            'size_bytes': self.size_bytes,
            'token_count': self.token_count,
            'mime_type': self.mime_type,
            'summary': self.summary,
            'created_at': self.created_at
        }

class LargeFileManager:
    """Manages externalization of large files."""
    
    # Thresholds
    SIZE_THRESHOLD_BYTES = 10 * 1024  # 10KB
    TOKEN_THRESHOLD = 2000  # 2000 tokens
    
    def __init__(self, store: ContextStore, base_dir: str = None):
        self.store = store
        self.base_dir = Path(base_dir or os.path.expanduser("~/.hermes/large-files"))
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._auxiliary_client = None
        self._ensure_table()
    
    def _ensure_table(self):
        """Ensure large_files table exists."""
        conn = self.store._get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS large_files (
                file_id TEXT PRIMARY KEY,
                conversation_id INTEGER NOT NULL REFERENCES conversations(conversation_id),
                session_id TEXT NOT NULL,
                original_name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                size_bytes INTEGER DEFAULT 0,
                token_count INTEGER DEFAULT 0,
                mime_type TEXT DEFAULT 'application/octet-stream',
                summary TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_lf_conv ON large_files(conversation_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_lf_session ON large_files(session_id)
        """)
        conn.commit()
    
    def _call_llm_for_summary(
        self,
        prompt: str,
        max_tokens: int = 300,
        temperature: float = 0.3
    ) -> Optional[str]:
        """Call LLM for summary generation."""
        try:
            from agent.auxiliary_client import call_llm
            response = call_llm(
                task="compression",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                temperature=temperature
            )
            
            content = response.choices[0].message.content
            if not isinstance(content, str):
                content = str(content) if content else ""
            return content.strip()
            
        except Exception as e:
            print(f"❌ LLM call failed: {e}")
            return None
    
    def _generate_file_id(self, content: str, session_id: str) -> str:
        """Generate deterministic file ID."""
        key = f"{session_id}:{hashlib.sha256(content.encode()).hexdigest()}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]
    
    def _calculate_hash(self, content: str) -> str:
        """Calculate content hash."""
        return hashlib.sha256(content.encode()).hexdigest()
    
    def _get_storage_path(self, file_id: str, session_id: str) -> Path:
        """Get storage path for a file."""
        # Organize by session to avoid too many files in one directory
        session_dir = self.base_dir / session_id[:8]
        session_dir.mkdir(exist_ok=True)
        return session_dir / f"{file_id}.txt"
    
    def should_externalize(
        self,
        content: str,
        token_count: int = None
    ) -> bool:
        """Check if content should be externalized."""
        if token_count is None:
            from agent.model_metadata import estimate_tokens_rough
            token_count = estimate_tokens_rough(content)
        
        size_bytes = len(content.encode('utf-8'))
        
        return (
            size_bytes > self.SIZE_THRESHOLD_BYTES or
            token_count > self.TOKEN_THRESHOLD
        )
    
    async def externalize(
        self,
        content: str,
        session_id: str,
        conversation_id: int,
        original_name: str = None,
        mime_type: str = "text/plain"
    ) -> Optional[LargeFileMetadata]:
        """Externalize large content to disk.
        
        Args:
            content: Content to externalize
            session_id: Session ID
            conversation_id: Conversation ID
            original_name: Original filename (optional)
            mime_type: MIME type
            
        Returns:
            LargeFileMetadata or None if not needed
        """
        # Check if externalization is needed
        from agent.model_metadata import estimate_tokens_rough
        token_count = estimate_tokens_rough(content)
        
        if not self.should_externalize(content, token_count):
            return None
        
        # Generate metadata
        file_id = self._generate_file_id(content, session_id)
        content_hash = self._calculate_hash(content)
        size_bytes = len(content.encode('utf-8'))
        
        # Check if already externalized
        existing = self._get_by_hash(content_hash, session_id)
        if existing:
            return existing
        
        # Generate summary
        summary = self._generate_summary(content)
        
        # Store file on disk
        file_path = self._get_storage_path(file_id, session_id)
        file_path.write_text(content, encoding='utf-8')
        
        # Store metadata in database
        import datetime
        created_at = datetime.datetime.utcnow().isoformat()
        
        conn = self.store._get_conn()
        conn.execute("""
            INSERT INTO large_files 
            (file_id, conversation_id, session_id, original_name, file_path,
             content_hash, size_bytes, token_count, mime_type, summary, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            file_id,
            conversation_id,
            session_id,
            original_name or f"large_content_{file_id[:8]}",
            str(file_path),
            content_hash,
            size_bytes,
            token_count,
            mime_type,
            summary,
            created_at
        ))
        conn.commit()
        
        return LargeFileMetadata(
            file_id=file_id,
            conversation_id=conversation_id,
            session_id=session_id,
            original_name=original_name or f"large_content_{file_id[:8]}",
            file_path=str(file_path),
            content_hash=content_hash,
            size_bytes=size_bytes,
            token_count=token_count,
            mime_type=mime_type,
            summary=summary,
            created_at=created_at
        )
    
    def _generate_summary(self, content: str) -> str:
        """Generate exploration summary for large content."""
        try:
            # Truncate content for summary generation
            preview = content[:5000] if len(content) > 5000 else content
            
            prompt = f"""Summarize this large content for quick exploration.
            
Provide:
1. Content type and structure
2. Key sections or topics
3. Important data points or findings
4. File size: {len(content)} characters

Content preview:
{preview}

Brief summary (200-300 tokens):"""
            
            summary = self._call_llm_for_summary(
                prompt,
                max_tokens=300,
                temperature=0.3
            )
            
            return summary if summary else f"Large content ({len(content)} chars). Summary generation failed."
            
        except Exception as e:
            return f"Large content ({len(content)} chars). Summary generation failed: {e}"
    
    def _get_by_hash(
        self,
        content_hash: str,
        session_id: str
    ) -> Optional[LargeFileMetadata]:
        """Check if content already externalized."""
        conn = self.store._get_conn()
        row = conn.execute(
            """SELECT * FROM large_files 
               WHERE content_hash = ? AND session_id = ?""",
            (content_hash, session_id)
        ).fetchone()
        
        if row:
            return LargeFileMetadata(
                file_id=row['file_id'],
                conversation_id=row['conversation_id'],
                session_id=row['session_id'],
                original_name=row['original_name'],
                file_path=row['file_path'],
                content_hash=row['content_hash'],
                size_bytes=row['size_bytes'],
                token_count=row['token_count'],
                mime_type=row['mime_type'],
                summary=row['summary'],
                created_at=row['created_at']
            )
        return None
    
    def get_file(self, file_id: str) -> Optional[LargeFileMetadata]:
        """Get file metadata by ID."""
        conn = self.store._get_conn()
        row = conn.execute(
            "SELECT * FROM large_files WHERE file_id = ?",
            (file_id,)
        ).fetchone()
        
        if not row:
            return None
        
        return LargeFileMetadata(
            file_id=row['file_id'],
            conversation_id=row['conversation_id'],
            session_id=row['session_id'],
            original_name=row['original_name'],
            file_path=row['file_path'],
            content_hash=row['content_hash'],
            size_bytes=row['size_bytes'],
            token_count=row['token_count'],
            mime_type=row['mime_type'],
            summary=row['summary'],
            created_at=row['created_at']
        )
    
    def read_content(self, file_id: str) -> Optional[str]:
        """Read externalized file content."""
        metadata = self.get_file(file_id)
        if not metadata:
            return None
        
        file_path = Path(metadata.file_path)
        if not file_path.exists():
            return None
        
        return file_path.read_text(encoding='utf-8')
    
    def list_files(
        self,
        conversation_id: int = None,
        session_id: str = None,
        limit: int = 100
    ) -> List[LargeFileMetadata]:
        """List externalized files."""
        conn = self.store._get_conn()
        
        query = "SELECT * FROM large_files"
        params = []
        
        conditions = []
        if conversation_id:
            conditions.append("conversation_id = ?")
            params.append(conversation_id)
        if session_id:
            conditions.append("session_id = ?")
            params.append(session_id)
        
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        
        rows = conn.execute(query, params).fetchall()
        
        return [
            LargeFileMetadata(
                file_id=row['file_id'],
                conversation_id=row['conversation_id'],
                session_id=row['session_id'],
                original_name=row['original_name'],
                file_path=row['file_path'],
                content_hash=row['content_hash'],
                size_bytes=row['size_bytes'],
                token_count=row['token_count'],
                mime_type=row['mime_type'],
                summary=row['summary'],
                created_at=row['created_at']
            )
            for row in rows
        ]
    
    def search_files(
        self,
        query: str,
        conversation_id: int = None,
        limit: int = 20
    ) -> List[LargeFileMetadata]:
        """Search files by summary content."""
        conn = self.store._get_conn()
        
        sql = """SELECT * FROM large_files 
                 WHERE summary LIKE ?"""
        params = [f'%{query}%']
        
        if conversation_id:
            sql += " AND conversation_id = ?"
            params.append(conversation_id)
        
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        
        rows = conn.execute(sql, params).fetchall()
        
        return [
            LargeFileMetadata(
                file_id=row['file_id'],
                conversation_id=row['conversation_id'],
                session_id=row['session_id'],
                original_name=row['original_name'],
                file_path=row['file_path'],
                content_hash=row['content_hash'],
                size_bytes=row['size_bytes'],
                token_count=row['token_count'],
                mime_type=row['mime_type'],
                summary=row['summary'],
                created_at=row['created_at']
            )
            for row in rows
        ]
    
    def delete_file(self, file_id: str) -> bool:
        """Delete externalized file."""
        metadata = self.get_file(file_id)
        if not metadata:
            return False
        
        # Delete from disk
        file_path = Path(metadata.file_path)
        if file_path.exists():
            file_path.unlink()
        
        # Delete from database
        conn = self.store._get_conn()
        conn.execute("DELETE FROM large_files WHERE file_id = ?", (file_id,))
        conn.commit()
        
        return True
    
    def cleanup_old_files(self, days: int = 30) -> int:
        """Delete files older than specified days."""
        conn = self.store._get_conn()
        
        import datetime
        cutoff = (datetime.datetime.utcnow() - datetime.timedelta(days=days)).isoformat()
        
        # Get old files
        old_files = conn.execute(
            "SELECT file_id, file_path FROM large_files WHERE created_at < ?",
            (cutoff,)
        ).fetchall()
        
        deleted = 0
        for row in old_files:
            file_path = Path(row['file_path'])
            if file_path.exists():
                file_path.unlink()
            deleted += 1
        
        # Delete from database
        conn.execute("DELETE FROM large_files WHERE created_at < ?", (cutoff,))
        conn.commit()
        
        return deleted
    
    def get_stats(self) -> Dict[str, Any]:
        """Get large file statistics."""
        conn = self.store._get_conn()
        
        count = conn.execute("SELECT COUNT(*) FROM large_files").fetchone()[0]
        total_size = conn.execute("SELECT COALESCE(SUM(size_bytes), 0) FROM large_files").fetchone()[0]
        total_tokens = conn.execute("SELECT COALESCE(SUM(token_count), 0) FROM large_files").fetchone()[0]
        
        return {
            'file_count': count,
            'total_size_mb': round(total_size / 1024 / 1024, 2),
            'total_tokens': total_tokens,
            'storage_dir': str(self.base_dir)
        }

# Global instance
large_file_manager = None

def get_large_file_manager(store: ContextStore = None) -> LargeFileManager:
    """Get or create global large file manager instance."""
    global large_file_manager
    if large_file_manager is None:
        if store is None:
            from agent.context_store import ContextStore
            store = ContextStore()
        large_file_manager = LargeFileManager(store)
    return large_file_manager
