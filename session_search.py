"""
Session Search Tool - Search within current conversation history.

Provides lcm_grep-like functionality for searching compressed/older messages
within the current session context.
"""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import re
import sqlite3

@dataclass
class SearchResult:
    """Search result with context."""
    message_id: int
    role: str
    content: str
    score: float
    matched_text: str
    context_before: str = ""
    context_after: str = ""

class SessionSearch:
    """Search within conversation history."""
    
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.db_path = "/root/.hermes/context-store.db"
    
    def _get_conversation_id(self) -> Optional[int]:
        """Get conversation ID for this session."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        
        row = conn.execute(
            "SELECT conversation_id FROM conversations WHERE session_id = ?",
            (self.session_id,)
        ).fetchone()
        
        conn.close()
        return row['conversation_id'] if row else None
    
    def grep(
        self,
        pattern: str,
        regex: bool = False,
        case_sensitive: bool = False,
        limit: int = 20,
        context_lines: int = 2
    ) -> List[SearchResult]:
        """Search messages using text or regex pattern.
        
        Args:
            pattern: Search pattern (text or regex)
            regex: If True, treat pattern as regex
            case_sensitive: Case-sensitive search
            limit: Max results
            context_lines: Number of context messages to include
        """
        conversation_id = self._get_conversation_id()
        if not conversation_id:
            return []
        
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        
        # Get all messages for this conversation
        messages = conn.execute(
            """SELECT * FROM messages 
               WHERE conversation_id = ?
               ORDER BY seq""",
            (conversation_id,)
        ).fetchall()
        
        conn.close()
        
        results = []
        
        for i, msg in enumerate(messages):
            text = msg['content']
            
            if regex:
                flags = 0 if case_sensitive else re.IGNORECASE
                match = re.search(pattern, text, flags)
                if match:
                    matched_text = match.group(0)
                    score = 1.0
                else:
                    continue
            else:
                if case_sensitive:
                    if pattern in text:
                        matched_text = pattern
                        score = 1.0
                    else:
                        continue
                else:
                    if pattern.lower() in text.lower():
                        matched_text = pattern
                        score = 1.0
                    else:
                        continue
            
            # Get context
            context_before = ""
            context_after = ""
            
            if context_lines > 0:
                before_msgs = messages[max(0, i-context_lines):i]
                after_msgs = messages[i+1:min(len(messages), i+1+context_lines)]
                
                context_before = "\n".join([f"[{m['role']}]: {m['content'][:100]}..." for m in before_msgs])
                context_after = "\n".join([f"[{m['role']}]: {m['content'][:100]}..." for m in after_msgs])
            
            results.append(SearchResult(
                message_id=msg['message_id'],
                role=msg['role'],
                content=msg['content'],
                score=score,
                matched_text=matched_text,
                context_before=context_before,
                context_after=context_after
            ))
            
            if len(results) >= limit:
                break
        
        return results
    
    def full_text_search(
        self,
        query: str,
        limit: int = 20
    ) -> List[Tuple[Dict[str, Any], float]]:
        """Full-text search using SQLite FTS."""
        conversation_id = self._get_conversation_id()
        if not conversation_id:
            return []
        
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        
        # Use FTS5 to search
        try:
            rows = conn.execute(
                """SELECT m.*, rank 
                   FROM messages_fts fts
                   JOIN messages m ON m.message_id = fts.rowid
                   WHERE messages_fts MATCH ? AND m.conversation_id = ?
                   ORDER BY rank
                   LIMIT ?""",
                (query, conversation_id, limit)
            ).fetchall()
            
            results = []
            for row in rows:
                results.append(({
                    'id': row['message_id'],
                    'role': row['role'],
                    'content': row['content'],
                    'seq': row['seq'],
                    'created_at': row['created_at']
                }, row['rank']))
            
            return results
            
        except Exception as e:
            print(f"FTS search error: {e}")
            return []
        finally:
            conn.close()
    
    def find_topic(
        self,
        keywords: List[str],
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Find messages related to specific topic/keywords."""
        all_results = []
        
        for keyword in keywords:
            results = self.grep(keyword, limit=limit*2)
            all_results.extend(results)
        
        # Deduplicate by message_id
        seen_ids = set()
        unique_results = []
        for result in all_results:
            if result.message_id not in seen_ids:
                seen_ids.add(result.message_id)
                unique_results.append(result)
        
        # Sort by seq (most recent first)
        unique_results.sort(key=lambda x: x.message_id, reverse=True)
        
        return [{'message_id': r.message_id, 'role': r.role, 'content': r.content} for r in unique_results[:limit]]
    
    def get_timeline(
        self,
        start_seq: Optional[int] = None,
        end_seq: Optional[int] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get messages in sequence range."""
        conversation_id = self._get_conversation_id()
        if not conversation_id:
            return []
        
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        
        query = "SELECT * FROM messages WHERE conversation_id = ?"
        params = [conversation_id]
        
        if start_seq:
            query += " AND seq >= ?"
            params.append(start_seq)
        
        if end_seq:
            query += " AND seq <= ?"
            params.append(end_seq)
        
        query += " ORDER BY seq LIMIT ?"
        params.append(limit)
        
        rows = conn.execute(query, params).fetchall()
        conn.close()
        
        return [{
            'message_id': row['message_id'],
            'role': row['role'],
            'content': row['content'],
            'seq': row['seq'],
            'created_at': row['created_at']
        } for row in rows]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get session statistics."""
        conversation_id = self._get_conversation_id()
        if not conversation_id:
            return {'error': 'Session not found'}
        
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        
        msg_count = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE conversation_id = ?",
            (conversation_id,)
        ).fetchone()[0]
        
        total_tokens = conn.execute(
            "SELECT COALESCE(SUM(token_count), 0) FROM messages WHERE conversation_id = ?",
            (conversation_id,)
        ).fetchone()[0]
        
        conn.close()
        
        return {
            'session_id': self.session_id,
            'conversation_id': conversation_id,
            'message_count': msg_count,
            'total_tokens': total_tokens
        }
