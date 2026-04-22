"""
Lossless Context System - Unified interface for all context enhancements.

Integrates:
- DAG Summary Manager (multi-level summarization)
- DAG Traversal (expand/describe tools)
- Large File Manager (externalization)
- Session Search (in-session search)
"""

import asyncio
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass

from agent.context_store import ContextStore
from agent.dag_summary import DAGSummaryManager, get_dag_manager, SummaryDepth
from agent.dag_traversal import DAGTraversal, get_dag_traversal
from agent.large_file_manager import LargeFileManager, get_large_file_manager
from agent.session_search import SessionSearch

@dataclass
class ContextState:
    """Current state of context for a conversation."""
    conversation_id: int
    session_id: str
    message_count: int
    summary_stats: Dict[str, Any]
    large_file_stats: Dict[str, Any]
    total_tokens: int

class LosslessContextSystem:
    """Unified system for lossless context management."""
    
    def __init__(self, db_path: str = None):
        """Initialize the lossless context system."""
        self.store = ContextStore(db_path)
        self.dag_manager = get_dag_manager(self.store)
        self.dag_traversal = get_dag_traversal(self.store)
        self.large_file_manager = get_large_file_manager(self.store)
        self._session_searches = {}
    
    def get_or_create_conversation(self, session_id: str) -> int:
        """Get or create conversation ID for a session."""
        conn = self.store._get_conn()
        
        # Try to get existing conversation
        row = conn.execute(
            "SELECT conversation_id FROM conversations WHERE session_id = ?",
            (session_id,)
        ).fetchone()
        
        if row:
            return row['conversation_id']
        
        # Create new conversation
        cursor = conn.execute(
            "INSERT INTO conversations (session_id) VALUES (?)",
            (session_id,)
        )
        conn.commit()
        return cursor.lastrowid
    
    def get_session_search(self, session_id: str) -> SessionSearch:
        """Get or create session search instance."""
        if session_id not in self._session_searches:
            self._session_searches[session_id] = SessionSearch(session_id)
        return self._session_searches[session_id]
    
    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        token_count: int = 0,
        tool_call_id: str = None
    ) -> Dict[str, Any]:
        """Add a message to the context system.
        
        Automatically handles:
        - Large file externalization
        - Message storage
        - Automatic summarization triggers
        
        Args:
            session_id: Session ID
            role: Message role (user/assistant/system/tool)
            content: Message content
            token_count: Token count
            tool_call_id: Tool call ID (for tool messages)
            
        Returns:
            Result with message_id and any actions taken
        """
        conversation_id = self.get_or_create_conversation(session_id)
        conn = self.store._get_conn()
        
        result = {
            'session_id': session_id,
            'conversation_id': conversation_id,
            'actions': []
        }
        
        # Check for large file externalization
        if self.large_file_manager.should_externalize(content, token_count):
            metadata = self.large_file_manager.externalize(
                content=content,
                session_id=session_id,
                conversation_id=conversation_id
            )
            if metadata:
                # Store reference instead of full content
                content = f"[Large file externalized: {metadata.file_id}]\n{metadata.summary}"
                token_count = 50  # Approximate for reference
                result['actions'].append({
                    'type': 'file_externalized',
                    'file_id': metadata.file_id,
                    'original_size': metadata.size_bytes
                })
        
        # Get next sequence number
        max_seq = conn.execute(
            "SELECT COALESCE(MAX(seq), 0) FROM messages WHERE conversation_id = ?",
            (conversation_id,)
        ).fetchone()[0]
        next_seq = max_seq + 1
        
        # Store message
        cursor = conn.execute(
            """INSERT INTO messages 
               (conversation_id, seq, role, content, tool_call_id, token_count)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (conversation_id, next_seq, role, content, tool_call_id, token_count)
        )
        conn.commit()
        
        message_id = cursor.lastrowid
        result['message_id'] = message_id
        result['seq'] = next_seq
        
        # Check if summarization is needed
        msg_count = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE conversation_id = ?",
            (conversation_id,)
        ).fetchone()[0]
        
        # Auto-summarize every 20 messages
        if msg_count > 0 and msg_count % 20 == 0:
            summary_result = self.dag_manager.auto_summarize_conversation(
                conversation_id=conversation_id,
                session_id=session_id,
                batch_size=10
            )
            result['actions'].append({
                'type': 'auto_summarize',
                'result': summary_result
            })
        
        return result
    
    def get_context(
        self,
        session_id: str,
        max_tokens: int = 50000,
        include_summaries: bool = True,
        include_messages: bool = True
    ) -> Dict[str, Any]:
        """Get reconstructed context for a session.
        
        Assembles context from:
        - Recent messages (tail)
        - Relevant summaries (DAG)
        - Large file references
        
        Args:
            session_id: Session ID
            max_tokens: Maximum tokens to include
            include_summaries: Whether to include summaries
            include_messages: Whether to include messages
            
        Returns:
            Assembled context
        """
        conversation_id = self.get_or_create_conversation(session_id)
        conn = self.store._get_conn()
        
        context = {
            'session_id': session_id,
            'conversation_id': conversation_id,
            'items': [],
            'total_tokens': 0
        }
        
        # Get recent messages (tail)
        if include_messages:
            messages = conn.execute(
                """SELECT * FROM messages 
                   WHERE conversation_id = ?
                   ORDER BY seq DESC
                   LIMIT 50""",
                (conversation_id,)
            ).fetchall()
            
            for msg in reversed(messages):
                if context['total_tokens'] + msg['token_count'] <= max_tokens:
                    context['items'].append({
                        'type': 'message',
                        'message_id': msg['message_id'],
                        'seq': msg['seq'],
                        'role': msg['role'],
                        'content': msg['content'],
                        'token_count': msg['token_count'],
                        'created_at': msg['created_at']
                    })
                    context['total_tokens'] += msg['token_count']
        
        # Get summaries if requested
        if include_summaries:
            summaries = self.store.get_summaries(conversation_id)
            
            for summary in summaries:
                if context['total_tokens'] + summary['token_count'] <= max_tokens:
                    context['items'].append({
                        'type': 'summary',
                        'summary_id': summary['summary_id'],
                        'depth': summary['depth'],
                        'kind': summary['kind'],
                        'content': summary['content'],
                        'token_count': summary['token_count'],
                        'time_range': (summary['earliest_at'], summary['latest_at'])
                    })
                    context['total_tokens'] += summary['token_count']
        
        return context
    
    def search(
        self,
        session_id: str,
        query: str,
        search_messages: bool = True,
        search_summaries: bool = True,
        search_files: bool = True,
        limit: int = 20
    ) -> Dict[str, Any]:
        """Search across all context types.
        
        Args:
            session_id: Session ID
            query: Search query
            search_messages: Search in messages
            search_summaries: Search in summaries
            search_files: Search in large files
            limit: Maximum results
            
        Returns:
            Search results from all sources
        """
        conversation_id = self.get_or_create_conversation(session_id)
        
        results = {
            'query': query,
            'messages': [],
            'summaries': [],
            'files': []
        }
        
        # Search messages
        if search_messages:
            search = self.get_session_search(session_id)
            msg_results = search.full_text_search(query, limit=limit)
            results['messages'] = [
                {
                    'message_id': msg['id'],
                    'role': msg['role'],
                    'content': msg['content'][:200] + "..." if len(msg['content']) > 200 else msg['content'],
                    'score': score
                }
                for msg, score in msg_results
            ]
        
        # Search summaries
        if search_summaries:
            summary_results = self.dag_traversal.search_summaries(
                conversation_id,
                query,
                max_results=limit
            )
            results['summaries'] = summary_results
        
        # Search large files
        if search_files:
            file_results = self.large_file_manager.search_files(
                query,
                conversation_id=conversation_id,
                limit=limit
            )
            results['files'] = [
                {
                    'file_id': f.file_id,
                    'original_name': f.original_name,
                    'summary': f.summary[:200] + "...",
                    'size_mb': round(f.size_bytes / 1024 / 1024, 2)
                }
                for f in file_results
            ]
        
        return results
    
    def describe_summary(self, summary_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed information about a summary."""
        result = self.dag_traversal.describe_summary(summary_id)
        if result:
            return {
                'summary_id': result.summary_id,
                'depth': result.depth,
                'kind': result.kind,
                'content': result.content,
                'token_count': result.token_count,
                'source_count': result.source_count,
                'time_range': result.time_range,
                'sources': result.sources
            }
        return None
    
    def expand_summary(
        self,
        summary_id: str,
        max_depth: int = 10,
        include_content: bool = True
    ) -> Optional[Dict[str, Any]]:
        """Expand a summary to its sources."""
        result = self.dag_traversal.expand_summary(
            summary_id,
            max_depth=max_depth,
            include_content=include_content
        )
        if result:
            return {
                'summary_id': result.summary_id,
                'expanded_items': result.expanded_items,
                'total_messages': result.total_messages,
                'depth_traversed': result.depth_traversed
            }
        return None
    
    def get_messages_from_summary(self, summary_id: str) -> List[Dict[str, Any]]:
        """Get all messages covered by a summary."""
        return self.dag_traversal.get_messages_from_summary(summary_id)
    
    def get_state(self, session_id: str) -> ContextState:
        """Get current context state for a session."""
        conversation_id = self.get_or_create_conversation(session_id)
        conn = self.store._get_conn()
        
        # Message count
        msg_count = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE conversation_id = ?",
            (conversation_id,)
        ).fetchone()[0]
        
        # Total tokens
        total_tokens = conn.execute(
            "SELECT COALESCE(SUM(token_count), 0) FROM messages WHERE conversation_id = ?",
            (conversation_id,)
        ).fetchone()[0]
        
        # Summary stats
        summary_stats = self.dag_manager.get_summary_stats(conversation_id)
        
        # Large file stats
        large_file_stats = self.large_file_manager.get_stats()
        
        return ContextState(
            conversation_id=conversation_id,
            session_id=session_id,
            message_count=msg_count,
            summary_stats=summary_stats,
            large_file_stats=large_file_stats,
            total_tokens=total_tokens
        )
    
    def cleanup(self, days: int = 30) -> Dict[str, Any]:
        """Clean up old data."""
        # Clean up old sessions
        conn = self.store._get_conn()
        import datetime
        cutoff = (datetime.datetime.utcnow() - datetime.timedelta(days=days)).isoformat()
        
        old_convs = conn.execute(
            "SELECT conversation_id FROM conversations WHERE created_at < ?",
            (cutoff,)
        ).fetchall()
        
        conv_count = len(old_convs)
        for row in old_convs:
            conn.execute(
                "DELETE FROM conversations WHERE conversation_id = ?",
                (row['conversation_id'],)
            )
        
        conn.commit()
        
        # Clean up large files
        file_count = self.large_file_manager.cleanup_old_files(days)
        
        return {
            'conversations_deleted': conv_count,
            'files_deleted': file_count,
            'days_threshold': days
        }

# Global instance
lossless_system = None

def get_lossless_system(db_path: str = None) -> LosslessContextSystem:
    """Get or create global lossless context system instance."""
    global lossless_system
    if lossless_system is None:
        lossless_system = LosslessContextSystem(db_path)
    return lossless_system
