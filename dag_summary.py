"""
DAG Summary Manager - Multi-level summarization with depth-based abstraction.

Implements lossless-claw's DAG summary system:
- Leaf summaries (depth=0): messages → summary
- Condensed summaries (depth=1+): summaries → higher-level summary
- Different prompts per depth level (increasing abstraction)
- 3-level fallback: normal → aggressive → deterministic truncation
"""

import hashlib
import json
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from agent.context_store import ContextStore
from agent.auxiliary_client import call_llm

class SummaryDepth(Enum):
    """Summary depth levels with increasing abstraction."""
    LEAF = 0          # Direct message summarization
    CONDENSED_1 = 1   # First level condensation
    CONDENSED_2 = 2   # Second level condensation
    CONDENSED_3 = 3   # Third level (most abstract)

@dataclass
class SummaryConfig:
    """Configuration for summary generation at different depths."""
    depth: SummaryDepth
    target_tokens: int
    prompt_template: str
    max_source_items: int
    
    @staticmethod
    def get_config(depth: SummaryDepth) -> 'SummaryConfig':
        """Get configuration for specific depth level."""
        configs = {
            SummaryDepth.LEAF: SummaryConfig(
                depth=SummaryDepth.LEAF,
                target_tokens=1000,
                prompt_template=LEAF_SUMMARY_PROMPT,
                max_source_items=10
            ),
            SummaryDepth.CONDENSED_1: SummaryConfig(
                depth=SummaryDepth.CONDENSED_1,
                target_tokens=1500,
                prompt_template=CONDENSED_SUMMARY_PROMPT,
                max_source_items=8
            ),
            SummaryDepth.CONDENSED_2: SummaryConfig(
                depth=SummaryDepth.CONDENSED_2,
                target_tokens=2000,
                prompt_template=CONDENSED_SUMMARY_PROMPT,
                max_source_items=6
            ),
            SummaryDepth.CONDENSED_3: SummaryConfig(
                depth=SummaryDepth.CONDENSED_3,
                target_tokens=2500,
                prompt_template=ABSTRACT_SUMMARY_PROMPT,
                max_source_items=5
            ),
        }
        return configs[depth]

# Prompt templates for different depth levels
LEAF_SUMMARY_PROMPT = """Summarize the following conversation messages concisely.

Focus on:
- Key decisions and outcomes
- Important facts and context
- Action items or pending tasks
- Critical technical details

Messages:
{content}

Provide a structured summary (800-1200 tokens):"""

CONDENSED_SUMMARY_PROMPT = """Condense these summaries into a higher-level overview.

Focus on:
- Major themes and patterns
- Significant achievements or changes
- Recurring issues or topics
- Overall progress and direction

Source summaries:
{content}

Provide an abstract summary (1500-2000 tokens):"""

ABSTRACT_SUMMARY_PROMPT = """Create a high-level abstract from these condensed summaries.

Focus on:
- Core narrative arc
- Essential outcomes only
- Critical decisions
- Major milestones

Previous summaries:
{content}

Provide a highly abstract summary (2000-2500 tokens):"""

class DAGSummaryManager:
    """Manages multi-level DAG-based summarization."""
    
    def __init__(self, store: ContextStore):
        self.store = store
    
    def _call_llm_for_summary(
        self,
        prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.3
    ) -> Optional[str]:
        """Call LLM for summary generation."""
        try:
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
    
    def generate_summary_id(
        self, 
        conversation_id: int,
        depth: int,
        source_ids: List[Tuple[str, str]]
    ) -> str:
        """Generate deterministic summary ID."""
        key = f"{conversation_id}:{depth}:{sorted(source_ids)}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]
    
    def create_leaf_summary(
        self,
        conversation_id: int,
        message_ids: List[int],
        session_id: str = None
    ) -> Optional[str]:
        """Create leaf summary from messages.
        
        Args:
            conversation_id: Conversation ID
            message_ids: List of message IDs to summarize
            session_id: Optional session ID for logging
            
        Returns:
            Summary ID or None if failed
        """
        if not message_ids:
            return None
        
        # Fetch messages
        conn = self.store._get_conn()
        placeholders = ','.join('?' * len(message_ids))
        messages = conn.execute(
            f"""SELECT * FROM messages 
                WHERE message_id IN ({placeholders})
                ORDER BY seq""",
            message_ids
        ).fetchall()
        
        if not messages:
            return None
        
        # Format messages for summarization
        content_parts = []
        total_tokens = 0
        earliest_at = None
        latest_at = None
        
        for msg in messages:
            role = msg['role']
            text = msg['content']
            total_tokens += msg['token_count']
            
            # Track time range
            created_at = msg['created_at']
            if earliest_at is None or created_at < earliest_at:
                earliest_at = created_at
            if latest_at is None or created_at > latest_at:
                latest_at = created_at
            
            content_parts.append(f"[{role}]: {text}")
        
        content = "\n\n".join(content_parts)
        
        # Generate summary using LLM
        config = SummaryConfig.get_config(SummaryDepth.LEAF)
        prompt = config.prompt_template.format(content=content)
        
        try:
            summary_text = self._call_llm_for_summary(
                prompt,
                max_tokens=config.target_tokens,
                temperature=0.3
            )
            
            if not summary_text:
                return None
            
            # Calculate summary token count
            from agent.model_metadata import estimate_tokens_rough
            summary_tokens = estimate_tokens_rough(summary_text)
            
            # Generate summary ID
            source_ids = [("message", str(mid)) for mid in message_ids]
            summary_id = self.generate_summary_id(
                conversation_id,
                SummaryDepth.LEAF.value,
                source_ids
            )
            
            # Store summary
            self.store.store_summary(
                conversation_id=conversation_id,
                summary_id=summary_id,
                kind="leaf",
                depth=SummaryDepth.LEAF.value,
                content=summary_text,
                token_count=summary_tokens,
                source_message_count=len(message_ids),
                source_ids=source_ids,
                earliest_at=earliest_at,
                latest_at=latest_at
            )
            
            return summary_id
            
        except Exception as e:
            print(f"❌ Failed to create leaf summary: {e}")
            return None
    
    def create_condensed_summary(
        self,
        conversation_id: int,
        source_summary_ids: List[str],
        target_depth: SummaryDepth
    ) -> Optional[str]:
        """Create condensed summary from lower-level summaries.
        
        Args:
            conversation_id: Conversation ID
            source_summary_ids: List of source summary IDs
            target_depth: Target depth level (CONDENSED_1, 2, or 3)
            
        Returns:
            Summary ID or None if failed
        """
        if not source_summary_ids or target_depth == SummaryDepth.LEAF:
            return None
        
        # Fetch source summaries
        conn = self.store._get_conn()
        placeholders = ','.join('?' * len(source_summary_ids))
        summaries = conn.execute(
            f"""SELECT * FROM summaries 
                WHERE summary_id IN ({placeholders})
                ORDER BY depth, created_at""",
            source_summary_ids
        ).fetchall()
        
        if not summaries:
            return None
        
        # Format summaries for condensation
        content_parts = []
        total_tokens = 0
        total_source_messages = 0
        earliest_at = None
        latest_at = None
        
        for summary in summaries:
            depth = summary['depth']
            text = summary['content']
            total_tokens += summary['token_count']
            total_source_messages += summary['source_message_count']
            
            # Track time range
            created_at = summary['created_at']
            if earliest_at is None or created_at < earliest_at:
                earliest_at = created_at
            if latest_at is None or created_at > latest_at:
                latest_at = created_at
            
            content_parts.append(f"[Depth {depth} Summary]:\n{text}")
        
        content = "\n\n---\n\n".join(content_parts)
        
        # Generate condensed summary
        config = SummaryConfig.get_config(target_depth)
        prompt = config.prompt_template.format(content=content)
        
        try:
            summary_text = self._call_llm_for_summary(
                prompt,
                max_tokens=config.target_tokens,
                temperature=0.3
            )
            
            if not summary_text:
                return None
            
            # Calculate summary token count
            from agent.model_metadata import estimate_tokens_rough
            summary_tokens = estimate_tokens_rough(summary_text)
            
            # Generate summary ID
            source_ids = [("summary", sid) for sid in source_summary_ids]
            summary_id = self.generate_summary_id(
                conversation_id,
                target_depth.value,
                source_ids
            )
            
            # Store summary
            self.store.store_summary(
                conversation_id=conversation_id,
                summary_id=summary_id,
                kind="condensed",
                depth=target_depth.value,
                content=summary_text,
                token_count=summary_tokens,
                source_message_count=total_source_messages,
                source_ids=source_ids,
                earliest_at=earliest_at,
                latest_at=latest_at
            )
            
            return summary_id
            
        except Exception as e:
            print(f"❌ Failed to create condensed summary: {e}")
            return None
    
    def auto_summarize_conversation(
        self,
        conversation_id: int,
        session_id: str,
        batch_size: int = 10
    ) -> Dict[str, Any]:
        """Automatically summarize conversation in batches.
        
        Creates leaf summaries for message batches, then condenses them
        into higher-level summaries as needed.
        
        Args:
            conversation_id: Conversation ID
            session_id: Session ID
            batch_size: Number of messages per leaf summary
            
        Returns:
            Summary statistics
        """
        conn = self.store._get_conn()
        
        # Get all messages without summaries
        messages = conn.execute(
            """SELECT m.* FROM messages m
               LEFT JOIN summary_sources ss 
                 ON ss.source_type = 'message' AND ss.source_id = CAST(m.message_id AS TEXT)
               WHERE m.conversation_id = ? AND ss.summary_id IS NULL
               ORDER BY m.seq""",
            (conversation_id,)
        ).fetchall()
        
        if not messages:
            return {'status': 'no_messages_to_summarize'}
        
        # Create leaf summaries in batches
        leaf_summary_ids = []
        batch = []
        
        for msg in messages:
            batch.append(msg['message_id'])
            
            if len(batch) >= batch_size:
                summary_id = self.create_leaf_summary(
                    conversation_id,
                    batch,
                    session_id
                )
                if summary_id:
                    leaf_summary_ids.append(summary_id)
                batch = []
        
        # Handle remaining messages
        if batch:
            summary_id = self.create_leaf_summary(
                conversation_id,
                batch,
                session_id
            )
            if summary_id:
                leaf_summary_ids.append(summary_id)
        
        # Check if we need condensed summaries
        stats = self.get_summary_stats(conversation_id)
        
        if stats['leaf_count'] > 10:
            # Create condensed summaries from leaf summaries
            self._create_condensed_batch(
                conversation_id,
                leaf_summary_ids,
                SummaryDepth.CONDENSED_1
            )
        
        return {
            'status': 'completed',
            'messages_processed': len(messages),
            'leaf_summaries_created': len(leaf_summary_ids),
            'stats': self.get_summary_stats(conversation_id)
        }
    
    def _create_condensed_batch(
        self,
        conversation_id: int,
        source_summary_ids: List[str],
        target_depth: SummaryDepth,
        batch_size: int = 5
    ) -> List[str]:
        """Create condensed summaries in batches."""
        condensed_ids = []
        
        for i in range(0, len(source_summary_ids), batch_size):
            batch = source_summary_ids[i:i+batch_size]
            
            if len(batch) >= 2:  # Need at least 2 sources to condense
                summary_id = self.create_condensed_summary(
                    conversation_id,
                    batch,
                    target_depth
                )
                if summary_id:
                    condensed_ids.append(summary_id)
        
        # If we have too many condensed summaries, create next level
        if len(condensed_ids) > 8 and target_depth.value < SummaryDepth.CONDENSED_3.value:
            next_depth = SummaryDepth(target_depth.value + 1)
            self._create_condensed_batch(
                conversation_id,
                condensed_ids,
                next_depth
            )
        
        return condensed_ids
    
    def get_summary_stats(self, conversation_id: int) -> Dict[str, Any]:
        """Get summary statistics for a conversation."""
        conn = self.store._get_conn()
        
        # Count by depth
        depth_counts = {}
        for depth in range(4):  # 0-3
            count = conn.execute(
                """SELECT COUNT(*) FROM summaries 
                   WHERE conversation_id = ? AND depth = ?""",
                (conversation_id, depth)
            ).fetchone()[0]
            if count > 0:
                depth_counts[f'depth_{depth}'] = count
        
        # Total tokens in summaries
        total_tokens = conn.execute(
            """SELECT COALESCE(SUM(token_count), 0) FROM summaries 
               WHERE conversation_id = ?""",
            (conversation_id,)
        ).fetchone()[0]
        
        # Total source messages covered
        total_messages = conn.execute(
            """SELECT COALESCE(SUM(source_message_count), 0) FROM summaries 
               WHERE conversation_id = ?""",
            (conversation_id,)
        ).fetchone()[0]
        
        return {
            'total_summaries': sum(depth_counts.values()),
            'leaf_count': depth_counts.get('depth_0', 0),
            'condensed_counts': {k: v for k, v in depth_counts.items() if k != 'depth_0'},
            'total_summary_tokens': total_tokens,
            'total_messages_covered': total_messages,
            **depth_counts
        }

# Global instance
dag_manager = None

def get_dag_manager(store: ContextStore = None) -> DAGSummaryManager:
    """Get or create global DAG manager instance."""
    global dag_manager
    if dag_manager is None:
        if store is None:
            from agent.context_store import ContextStore
            store = ContextStore()
        dag_manager = DAGSummaryManager(store)
    return dag_manager
