"""
Lossless Context Monitor - Monitors message flow and stores in lossless system.

Provides a monitoring system that can be attached to the agent to automatically
store messages in the lossless system without modifying core code.
"""

import logging
import time
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

class MonitorState(Enum):
    """Monitor state."""
    DISABLED = "disabled"
    ENABLED = "enabled"
    PAUSED = "paused"

@dataclass
class MessageEvent:
    """Message event."""
    role: str
    content: str
    token_count: int = 0
    timestamp: float = 0.0
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.timestamp == 0.0:
            self.timestamp = time.time()
        if self.metadata is None:
            self.metadata = {}

class LosslessContextMonitor:
    """Monitors message flow and stores in lossless system."""
    
    def __init__(self, session_id: str = None):
        self.session_id = session_id
        self._state = MonitorState.DISABLED
        self._hooks = None
        self._message_queue = []
        self._max_queue_size = 100
        self._auto_flush_interval = 10  # seconds
        self._last_flush_time = 0.0
        self._hooks_enabled = False
    
    def enable(self, session_id: str = None) -> bool:
        """Enable monitoring for a session.
        
        Args:
            session_id: Session ID (optional)
            
        Returns:
            True if enabled successfully
        """
        if session_id:
            self.session_id = session_id
        
        if not self.session_id:
            logger.warning("Cannot enable monitoring: no session_id")
            return False
        
        try:
            from agent.lossless_hooks import get_lossless_hooks
            self._hooks = get_lossless_hooks()
            self._hooks.enable(self.session_id)
            self._hooks_enabled = True
            self._state = MonitorState.ENABLED
            self._last_flush_time = time.time()
            logger.info(f"Lossless context monitoring enabled for session: {self.session_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to enable monitoring: {e}")
            return False
    
    def disable(self):
        """Disable monitoring."""
        if self._hooks:
            self._hooks.disable()
        self._hooks_enabled = False
        self._state = MonitorState.DISABLED
        self._message_queue.clear()
        logger.info("Lossless context monitoring disabled")
    
    def pause(self):
        """Pause monitoring."""
        if self._state == MonitorState.ENABLED:
            self._state = MonitorState.PAUSED
            logger.info("Lossless context monitoring paused")
    
    def resume(self):
        """Resume monitoring."""
        if self._state == MonitorState.PAUSED:
            self._state = MonitorState.ENABLED
            logger.info("Lossless context monitoring resumed")
    
    def is_enabled(self) -> bool:
        """Check if monitoring is enabled."""
        return self._state == MonitorState.ENABLED and self._hooks_enabled
    
    def is_paused(self) -> bool:
        """Check if monitoring is paused."""
        return self._state == MonitorState.PAUSED
    
    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count for text."""
        try:
            from agent.model_metadata import estimate_tokens_rough
            return estimate_tokens_rough(text)
        except:
            # Fallback: rough estimate
            return len(text) // 4
    
    def _flush_queue(self):
        """Flush message queue to lossless system."""
        if not self._message_queue or not self.is_enabled():
            return
        
        try:
            for event in self._message_queue:
                self._hooks.on_message_sent(
                    role=event.role,
                    content=event.content,
                    token_count=event.token_count
                )
            
            self._message_queue.clear()
            self._last_flush_time = time.time()
            
        except Exception as e:
            logger.error(f"Failed to flush message queue: {e}")
    
    def _check_auto_flush(self):
        """Check if auto-flush is needed."""
        if not self._message_queue:
            return
        
        # Flush if queue is full
        if len(self._message_queue) >= self._max_queue_size:
            self._flush_queue()
            return
        
        # Flush if interval has passed
        current_time = time.time()
        if current_time - self._last_flush_time >= self._auto_flush_interval:
            self._flush_queue()
    
    def on_user_message(self, content: str, metadata: Dict[str, Any] = None) -> bool:
        """Handle user message.
        
        Args:
            content: Message content
            metadata: Optional metadata
            
        Returns:
            True if handled successfully
        """
        if self.is_paused():
            return True
        
        if not self.is_enabled():
            return False
        
        try:
            token_count = self._estimate_tokens(content)
            event = MessageEvent(
                role="user",
                content=content,
                token_count=token_count,
                metadata=metadata or {}
            )
            
            self._message_queue.append(event)
            self._check_auto_flush()
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to handle user message: {e}")
            return False
    
    def on_assistant_message(self, content: str, metadata: Dict[str, Any] = None) -> bool:
        """Handle assistant message.
        
        Args:
            content: Message content
            metadata: Optional metadata
            
        Returns:
            True if handled successfully
        """
        if self.is_paused():
            return True
        
        if not self.is_enabled():
            return False
        
        try:
            token_count = self._estimate_tokens(content)
            event = MessageEvent(
                role="assistant",
                content=content,
                token_count=token_count,
                metadata=metadata or {}
            )
            
            self._message_queue.append(event)
            self._check_auto_flush()
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to handle assistant message: {e}")
            return False
    
    def on_tool_message(self, tool_name: str, content: str, metadata: Dict[str, Any] = None) -> bool:
        """Handle tool message.
        
        Args:
            tool_name: Tool name
            content: Message content
            metadata: Optional metadata
            
        Returns:
            True if handled successfully
        """
        if self.is_paused():
            return True
        
        if not self.is_enabled():
            return False
        
        try:
            token_count = self._estimate_tokens(content)
            metadata = metadata or {}
            metadata['tool_name'] = tool_name
            
            event = MessageEvent(
                role="tool",
                content=content,
                token_count=token_count,
                metadata=metadata
            )
            
            self._message_queue.append(event)
            self._check_auto_flush()
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to handle tool message: {e}")
            return False
    
    def flush(self):
        """Manually flush message queue."""
        self._flush_queue()
    
    def get_context(self, max_tokens: int = 50000) -> Dict[str, Any]:
        """Get context for next turn.
        
        Args:
            max_tokens: Maximum tokens to include
            
        Returns:
            Context from lossless system
        """
        if not self.is_enabled():
            return {'skipped': 'monitoring not enabled'}
        
        try:
            # Flush any pending messages first
            self._flush_queue()
            
            return self._hooks.on_context_needed(max_tokens=max_tokens)
            
        except Exception as e:
            logger.error(f"Failed to get context: {e}")
            return {'error': str(e)}
    
    def search(self, query: str, limit: int = 10) -> Dict[str, Any]:
        """Search for information.
        
        Args:
            query: Search query
            limit: Maximum results
            
        Returns:
            Search results from lossless system
        """
        if not self.is_enabled():
            return {'skipped': 'monitoring not enabled'}
        
        try:
            return self._hooks.on_search_needed(query=query, limit=limit)
            
        except Exception as e:
            logger.error(f"Failed to search: {e}")
            return {'error': str(e)}
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics for the current session.
        
        Returns:
            Session statistics
        """
        if not self.is_enabled():
            return {'skipped': 'monitoring not enabled'}
        
        try:
            stats = self._hooks.get_stats()
            stats['queue_size'] = len(self._message_queue)
            stats['monitor_state'] = self._state.value
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {'error': str(e)}
    
    def get_monitor_stats(self) -> Dict[str, Any]:
        """Get monitor statistics.
        
        Returns:
            Monitor statistics
        """
        return {
            'session_id': self.session_id,
            'state': self._state.value,
            'hooks_enabled': self._hooks_enabled,
            'queue_size': len(self._message_queue),
            'max_queue_size': self._max_queue_size,
            'auto_flush_interval': self._auto_flush_interval,
            'last_flush_time': self._last_flush_time
        }

# Global instance
_monitor = None

def get_lossless_monitor() -> LosslessContextMonitor:
    """Get or create global lossless monitor instance."""
    global _monitor
    if _monitor is None:
        _monitor = LosslessContextMonitor()
    return _monitor

def enable_lossless_monitoring(session_id: str) -> bool:
    """Enable lossless monitoring for a session.
    
    Args:
        session_id: Session ID
        
    Returns:
        True if enabled successfully
    """
    monitor = get_lossless_monitor()
    return monitor.enable(session_id)

def disable_lossless_monitoring():
    """Disable lossless monitoring."""
    monitor = get_lossless_monitor()
    monitor.disable()

# Example usage
"""
# In your agent code:

from agent.lossless_monitor import get_lossless_monitor

# Enable monitoring
monitor = get_lossless_monitor()
monitor.enable(session_id="my_session")

# Store messages
monitor.on_user_message("Hello, how are you?")
monitor.on_assistant_message("I'm doing well, thank you!")

# Get context for next turn
context = monitor.get_context(max_tokens=50000)

# Search for information
results = monitor.search("query", limit=10)

# Get statistics
stats = monitor.get_stats()

# Disable when done
monitor.disable()
"""
