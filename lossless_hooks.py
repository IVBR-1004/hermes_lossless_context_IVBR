"""
Lossless Context Hooks - Hooks for integrating lossless context system.

Provides hooks that can be registered with the agent to automatically
store messages and retrieve context from the lossless system.
"""

import logging
from typing import Dict, Any, Optional, Callable
from functools import wraps

logger = logging.getLogger(__name__)

class LosslessContextHooks:
    """Hooks for integrating lossless context system with agent."""
    
    def __init__(self):
        self._enabled = False
        self._session_id = None
        self._integration = None
    
    def enable(self, session_id: str) -> bool:
        """Enable hooks for a session.
        
        Args:
            session_id: Session ID
            
        Returns:
            True if enabled successfully
        """
        try:
            from agent.context_integration import get_lossless_integration
            self._integration = get_lossless_integration(session_id)
            self._integration.enable(session_id)
            self._session_id = session_id
            self._enabled = True
            logger.info(f"Lossless context hooks enabled for session: {session_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to enable lossless hooks: {e}")
            return False
    
    def disable(self):
        """Disable hooks."""
        if self._integration:
            self._integration.disable()
        self._enabled = False
        self._session_id = None
        logger.info("Lossless context hooks disabled")
    
    def is_enabled(self) -> bool:
        """Check if hooks are enabled."""
        return self._enabled and self._integration is not None
    
    def on_message_sent(
        self,
        role: str,
        content: str,
        token_count: int = 0,
        tool_call_id: str = None
    ) -> Dict[str, Any]:
        """Hook called when a message is sent.
        
        Args:
            role: Message role (user/assistant/system/tool)
            content: Message content
            token_count: Token count
            tool_call_id: Tool call ID (for tool messages)
            
        Returns:
            Result from lossless system
        """
        if not self.is_enabled():
            return {'skipped': 'hooks not enabled'}
        
        try:
            return self._integration.store_message(
                role=role,
                content=content,
                token_count=token_count,
                tool_call_id=tool_call_id
            )
        except Exception as e:
            logger.error(f"Failed to store message in lossless system: {e}")
            return {'error': str(e)}
    
    def on_context_needed(
        self,
        max_tokens: int = 50000,
        include_summaries: bool = True,
        include_messages: bool = True
    ) -> Dict[str, Any]:
        """Hook called when context is needed.
        
        Args:
            max_tokens: Maximum tokens to include
            include_summaries: Whether to include summaries
            include_messages: Whether to include messages
            
        Returns:
            Context from lossless system
        """
        if not self.is_enabled():
            return {'skipped': 'hooks not enabled'}
        
        try:
            return self._integration.get_context(
                max_tokens=max_tokens,
                include_summaries=include_summaries,
                include_messages=include_messages
            )
        except Exception as e:
            logger.error(f"Failed to get context from lossless system: {e}")
            return {'error': str(e)}
    
    def on_search_needed(
        self,
        query: str,
        search_messages: bool = True,
        search_summaries: bool = True,
        search_files: bool = True,
        limit: int = 20
    ) -> Dict[str, Any]:
        """Hook called when search is needed.
        
        Args:
            query: Search query
            search_messages: Search in messages
            search_summaries: Search in summaries
            search_files: Search in large files
            limit: Maximum results
            
        Returns:
            Search results from lossless system
        """
        if not self.is_enabled():
            return {'skipped': 'hooks not enabled'}
        
        try:
            return self._integration.search(
                query=query,
                search_messages=search_messages,
                search_summaries=search_summaries,
                search_files=search_files,
                limit=limit
            )
        except Exception as e:
            logger.error(f"Failed to search in lossless system: {e}")
            return {'error': str(e)}
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics for the current session.
        
        Returns:
            Session statistics
        """
        if not self.is_enabled():
            return {'skipped': 'hooks not enabled'}
        
        try:
            return self._integration.get_stats()
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {'error': str(e)}

# Global instance
_hooks = None

def get_lossless_hooks() -> LosslessContextHooks:
    """Get or create global lossless hooks instance."""
    global _hooks
    if _hooks is None:
        _hooks = LosslessContextHooks()
    return _hooks

def enable_lossless_hooks(session_id: str) -> bool:
    """Enable lossless hooks for a session.
    
    Args:
        session_id: Session ID
        
    Returns:
        True if enabled successfully
    """
    hooks = get_lossless_hooks()
    return hooks.enable(session_id)

def disable_lossless_hooks():
    """Disable lossless hooks."""
    hooks = get_lossless_hooks()
    hooks.disable()

def with_lossless_context(func: Callable) -> Callable:
    """Decorator to enable lossless context for a function.
    
    Usage:
        @with_lossless_context
        def my_function(session_id, ...):
            # lossless hooks are automatically enabled
            ...
    
    Args:
        func: Function to decorate
        
    Returns:
        Decorated function
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        # Extract session_id from args or kwargs
        session_id = kwargs.get('session_id') or (args[0] if args else None)
        
        if session_id:
            hooks = get_lossless_hooks()
            hooks.enable(session_id)
        
        try:
            return func(*args, **kwargs)
        finally:
            if session_id:
                hooks = get_lossless_hooks()
                hooks.disable()
    
    return wrapper

# Example usage in agent code:
"""
from agent.lossless_hooks import get_lossless_hooks

# In message handling code:
hooks = get_lossless_hooks()
if hooks.is_enabled():
    # Store user message
    hooks.on_message_sent(
        role="user",
        content=user_message,
        token_count=estimate_tokens(user_message)
    )
    
    # Store assistant response
    hooks.on_message_sent(
        role="assistant",
        content=assistant_response,
        token_count=estimate_tokens(assistant_response)
    )
    
    # Get context for next turn
    context = hooks.on_context_needed(max_tokens=50000)
    
    # Search for relevant information
    search_results = hooks.on_search_needed("query", limit=10)
"""
