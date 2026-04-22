"""
Lossless Context Example - Example of integrating lossless context system.

This module provides examples of how to integrate the lossless context system
with the existing Hermes Agent without modifying core code.
"""

import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

class LosslessContextExample:
    """Example integration of lossless context system."""
    
    def __init__(self, session_id: str = None):
        self.session_id = session_id
        self._enabled = False
        self._hooks = None
    
    def enable(self, session_id: str = None) -> bool:
        """Enable lossless context for a session.
        
        Args:
            session_id: Session ID (optional)
            
        Returns:
            True if enabled successfully
        """
        if session_id:
            self.session_id = session_id
        
        if not self.session_id:
            logger.warning("Cannot enable lossless context: no session_id")
            return False
        
        try:
            from agent.lossless_hooks import get_lossless_hooks
            self._hooks = get_lossless_hooks()
            self._hooks.enable(self.session_id)
            self._enabled = True
            logger.info(f"Lossless context enabled for session: {self.session_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to enable lossless context: {e}")
            return False
    
    def disable(self):
        """Disable lossless context."""
        if self._hooks:
            self._hooks.disable()
        self._enabled = False
        logger.info("Lossless context disabled")
    
    def is_enabled(self) -> bool:
        """Check if lossless context is enabled."""
        return self._enabled and self._hooks is not None
    
    def on_user_message(self, message: str, token_count: int = 0) -> Dict[str, Any]:
        """Handle user message.
        
        Args:
            message: User message
            token_count: Token count
            
        Returns:
            Result from lossless system
        """
        if not self.is_enabled():
            return {'skipped': 'lossless not enabled'}
        
        try:
            return self._hooks.on_message_sent(
                role="user",
                content=message,
                token_count=token_count
            )
        except Exception as e:
            logger.error(f"Failed to store user message: {e}")
            return {'error': str(e)}
    
    def on_assistant_message(self, message: str, token_count: int = 0) -> Dict[str, Any]:
        """Handle assistant message.
        
        Args:
            message: Assistant message
            token_count: Token count
            
        Returns:
            Result from lossless system
        """
        if not self.is_enabled():
            return {'skipped': 'lossless not enabled'}
        
        try:
            return self._hooks.on_message_sent(
                role="assistant",
                content=message,
                token_count=token_count
            )
        except Exception as e:
            logger.error(f"Failed to store assistant message: {e}")
            return {'error': str(e)}
    
    def get_context(self, max_tokens: int = 50000) -> Dict[str, Any]:
        """Get context for next turn.
        
        Args:
            max_tokens: Maximum tokens to include
            
        Returns:
            Context from lossless system
        """
        if not self.is_enabled():
            return {'skipped': 'lossless not enabled'}
        
        try:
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
            return {'skipped': 'lossless not enabled'}
        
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
            return {'skipped': 'lossless not enabled'}
        
        try:
            return self._hooks.get_stats()
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {'error': str(e)}
