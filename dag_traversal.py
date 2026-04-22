"""
DAG Traversal Tools - Expand and describe summaries for deep context retrieval.

Implements lossless-claw's expand and describe functionality:
- lcm_describe: Quick lookup of summary details
- lcm_expand_query: Generate queries to traverse DAG back to original messages
- Context reconstruction along the DAG
"""

import json
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass

from agent.context_store import ContextStore

@dataclass
class DescribeResult:
    """Result of describing a summary."""
    summary_id: str
    depth: int
    kind: str
    content: str
    token_count: int
    source_count: int
    time_range: Tuple[str, str]
    sources: List[Tuple[str, str]]

@dataclass
class ExpandResult:
    """Result of expanding a summary to its sources."""
    summary_id: str
    expanded_items: List[Dict[str, Any]]
    total_messages: int
    depth_traversed: int

class DAGTraversal:
    """Tools for traversing the summary DAG."""
    
    def __init__(self, store: ContextStore):
        self.store = store
    
    def describe_summary(self, summary_id: str) -> Optional[DescribeResult]:
        """Get detailed information about a summary.
        
        Quick lookup - no LLM call needed.
        
        Args:
            summary_id: Summary ID to describe
            
        Returns:
            DescribeResult with summary details
        """
        summary = self.store.get_summary(summary_id)
        if not summary:
            return None
        
        return DescribeResult(
            summary_id=summary['summary_id'],
            depth=summary['depth'],
            kind=summary['kind'],
            content=summary['content'],
            token_count=summary['token_count'],
            source_count=summary['source_message_count'],
            time_range=(summary['earliest_at'], summary['latest_at']),
            sources=summary.get('sources', [])
        )
    
    def list_summaries(
        self,
        conversation_id: int,
        depth: Optional[int] = None
    ) -> List[DescribeResult]:
        """List all summaries for a conversation."""
        summaries = self.store.get_summaries(conversation_id, max_depth=depth)
        
        results = []
        for summary in summaries:
            results.append(DescribeResult(
                summary_id=summary['summary_id'],
                depth=summary['depth'],
                kind=summary['kind'],
                content=summary['content'][:200] + "..." if len(summary['content']) > 200 else summary['content'],
                token_count=summary['token_count'],
                source_count=summary['source_message_count'],
                time_range=(summary['earliest_at'], summary['latest_at']),
                sources=summary.get('sources', [])
            ))
        
        return results
    
    def expand_summary(
        self,
        summary_id: str,
        max_depth: int = 10,
        include_content: bool = True
    ) -> Optional[ExpandResult]:
        """Expand a summary by traversing back to its sources.
        
        Recursively follows the DAG to retrieve original messages
        or lower-level summaries.
        
        Args:
            summary_id: Summary ID to expand
            max_depth: Maximum depth to traverse
            include_content: Whether to include full content
            
        Returns:
            ExpandResult with expanded items
        """
        visited = set()
        expanded_items = []
        total_messages = 0
        max_depth_traversed = 0
        
        def _expand_recursive(sid: str, current_depth: int):
            nonlocal total_messages, max_depth_traversed
            
            if sid in visited or current_depth > max_depth:
                return
            
            visited.add(sid)
            max_depth_traversed = max(max_depth_traversed, current_depth)
            
            # Get summary details
            summary = self.store.get_summary(sid)
            if not summary:
                return
            
            # Check if this is a leaf (message sources)
            sources = summary.get('sources', [])
            
            item = {
                'summary_id': sid,
                'depth': summary['depth'],
                'kind': summary['kind'],
                'token_count': summary['token_count'],
                'source_count': summary['source_message_count'],
                'time_range': (summary['earliest_at'], summary['latest_at']),
                'sources': []
            }
            
            if include_content:
                item['content'] = summary['content']
            
            # Process sources
            for source_type, source_id in sources:
                if source_type == 'message':
                    # Fetch original message
                    conn = self.store._get_conn()
                    msg = conn.execute(
                        "SELECT * FROM messages WHERE message_id = ?",
                        (int(source_id),)
                    ).fetchone()
                    
                    if msg:
                        msg_item = {
                            'type': 'message',
                            'message_id': msg['message_id'],
                            'role': msg['role'],
                            'token_count': msg['token_count'],
                            'created_at': msg['created_at']
                        }
                        if include_content:
                            msg_item['content'] = msg['content']
                        
                        item['sources'].append(msg_item)
                        total_messages += 1
                
                elif source_type == 'summary':
                    # Recursively expand lower-level summary
                    _expand_recursive(source_id, current_depth + 1)
                    
                    item['sources'].append({
                        'type': 'summary',
                        'summary_id': source_id,
                        'depth': self.store.get_summary(source_id)['depth'] if self.store.get_summary(source_id) else None
                    })
            
            expanded_items.append(item)
        
        # Start expansion
        _expand_recursive(summary_id, 0)
        
        return ExpandResult(
            summary_id=summary_id,
            expanded_items=expanded_items,
            total_messages=total_messages,
            depth_traversed=max_depth_traversed
        )
    
    def get_messages_from_summary(
        self,
        summary_id: str,
        include_content: bool = True
    ) -> List[Dict[str, Any]]:
        """Get all original messages covered by a summary.
        
        Args:
            summary_id: Summary ID
            include_content: Whether to include message content
            
        Returns:
            List of message dictionaries
        """
        messages = []
        visited_summaries = set()
        
        def _collect_messages(sid: str):
            if sid in visited_summaries:
                return
            visited_summaries.add(sid)
            
            summary = self.store.get_summary(sid)
            if not summary:
                return
            
            sources = summary.get('sources', [])
            
            for source_type, source_id in sources:
                if source_type == 'message':
                    conn = self.store._get_conn()
                    msg = conn.execute(
                        "SELECT * FROM messages WHERE message_id = ?",
                        (int(source_id),)
                    ).fetchone()
                    
                    if msg:
                        msg_dict = {
                            'message_id': msg['message_id'],
                            'role': msg['role'],
                            'token_count': msg['token_count'],
                            'created_at': msg['created_at']
                        }
                        if include_content:
                            msg_dict['content'] = msg['content']
                        
                        messages.append(msg_dict)
                
                elif source_type == 'summary':
                    _collect_messages(source_id)
        
        _collect_messages(summary_id)
        
        # Sort by message_id (seq)
        messages.sort(key=lambda x: x['message_id'])
        return messages
    
    def search_summaries(
        self,
        conversation_id: int,
        query: str,
        max_results: int = 10
    ) -> List[Dict[str, Any]]:
        """Search summaries by content.
        
        Args:
            conversation_id: Conversation ID
            query: Search query
            max_results: Maximum results to return
            
        Returns:
            List of matching summaries with relevance
        """
        conn = self.store._get_conn()
        
        # Simple LIKE search (could be enhanced with FTS)
        summaries = conn.execute(
            """SELECT * FROM summaries 
               WHERE conversation_id = ? AND content LIKE ?
               ORDER BY depth, created_at
               LIMIT ?""",
            (conversation_id, f'%{query}%', max_results)
        ).fetchall()
        
        results = []
        for summary in summaries:
            # Calculate simple relevance (count of query occurrences)
            content_lower = summary['content'].lower()
            query_lower = query.lower()
            relevance = content_lower.count(query_lower)
            
            results.append({
                'summary_id': summary['summary_id'],
                'depth': summary['depth'],
                'kind': summary['kind'],
                'content_preview': summary['content'][:200] + "...",
                'token_count': summary['token_count'],
                'source_message_count': summary['source_message_count'],
                'relevance': relevance
            })
        
        # Sort by relevance
        results.sort(key=lambda x: x['relevance'], reverse=True)
        return results[:max_results]
    
    def reconstruct_context(
        self,
        conversation_id: int,
        summary_id: str,
        max_tokens: int = 50000
    ) -> Dict[str, Any]:
        """Reconstruct context from a summary.
        
        Assembles messages and summaries in chronological order
        up to a token limit.
        
        Args:
            conversation_id: Conversation ID
            summary_id: Starting summary ID
            max_tokens: Maximum tokens to include
            
        Returns:
            Reconstructed context with messages and summaries
        """
        # Get all messages from summary
        messages = self.get_messages_from_summary(summary_id, include_content=True)
        
        # Get summaries in time range
        summary = self.store.get_summary(summary_id)
        if not summary:
            return {'error': 'Summary not found'}
        
        summaries = self.store.get_summaries(conversation_id)
        
        # Filter summaries by time range
        relevant_summaries = []
        for s in summaries:
            if (s['earliest_at'] >= summary['earliest_at'] and 
                s['latest_at'] <= summary['latest_at']):
                relevant_summaries.append(s)
        
        # Assemble context within token limit
        context_items = []
        current_tokens = 0
        
        # Add summaries first (more abstract)
        for s in relevant_summaries:
            if current_tokens + s['token_count'] <= max_tokens:
                context_items.append({
                    'type': 'summary',
                    'summary_id': s['summary_id'],
                    'depth': s['depth'],
                    'content': s['content'],
                    'token_count': s['token_count'],
                    'time_range': (s['earliest_at'], s['latest_at'])
                })
                current_tokens += s['token_count']
        
        # Add messages
        for msg in messages:
            if current_tokens + msg['token_count'] <= max_tokens:
                context_items.append({
                    'type': 'message',
                    'message_id': msg['message_id'],
                    'role': msg['role'],
                    'content': msg['content'],
                    'token_count': msg['token_count'],
                    'created_at': msg['created_at']
                })
                current_tokens += msg['token_count']
        
        return {
            'summary_id': summary_id,
            'total_items': len(context_items),
            'total_tokens': current_tokens,
            'context': context_items
        }

# Global instance
dag_traversal = None

def get_dag_traversal(store: ContextStore = None) -> DAGTraversal:
    """Get or create global DAG traversal instance."""
    global dag_traversal
    if dag_traversal is None:
        if store is None:
            from agent.context_store import ContextStore
            store = ContextStore()
        dag_traversal = DAGTraversal(store)
    return dag_traversal
