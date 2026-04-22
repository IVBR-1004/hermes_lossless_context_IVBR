"""
Context Integration - Integrates lossless context system with existing context compressor.

This module provides a bridge between the new lossless context system
and the existing ContextCompressor, allowing seamless integration.
"""

import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

class LosslessContextIntegration:
    """Integrates lossless context system with ContextCompressor."""
    
    def __init__(self, session_id: str = None):
        """Initialize integration.
        
        Args:
            session_id: Session ID for the conversation
        """
        self.session_id = session_id
        self._lossless_system = None
        self._enabled = False
    
    def _get_lossless_system(self):
        """Lazy load lossless system."""
        if self._lossless_system is None:
            from agent.lossless_system import get_lossless_system
            self._lossless_system = get_lossless_system()
        return self._lossless_system
    
    def enable(self, session_id: str = None):
        """Enable lossless context integration.
        
        Args:
            session_id: Session ID (optional, uses existing if not provided)
        """
        if session_id:
            self.session_id = session_id
        
        if not self.session_id:
            logger.warning("Cannot enable lossless integration: no session_id")
            return False
        
        self._enabled = True
        logger.info(f"Lossless context integration enabled for session: {self.session_id}")
        return True
    
    def disable(self):
        """Disable lossless context integration."""
        self._enabled = False
        logger.info("Lossless context integration disabled")
    
    def is_enabled(self) -> bool:
        """Check if integration is enabled."""
        return self._enabled and self.session_id is not None
    
    def store_message(
        self,
        role: str,
        content: str,
        token_count: int = 0,
        tool_call_id: str = None
    ) -> Dict[str, Any]:
        """Store a message in the lossless system.
        
        Args:
            role: Message role (user/assistant/system/tool)
            content: Message content
            token_count: Token count
            tool_call_id: Tool call ID (for tool messages)
            
        Returns:
            Result with message_id and any actions taken
        """
        if not self.is_enabled():
            return {'error': 'Integration not enabled'}
        
        try:
            system = self._get_lossless_system()
            result = system.add_message(
                session_id=self.session_id,
                role=role,
                content=content,
                token_count=token_count,
                tool_call_id=tool_call_id
            )
            
            # Log actions
            if result.get('actions'):
                for action in result['actions']:
                    logger.info(f"Lossless action: {action}")
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to store message in lossless system: {e}")
            return {'error': str(e)}
    
    def get_context(
        self,
        max_tokens: int = 50000,
        include_summaries: bool = True,
        include_messages: bool = True
    ) -> Dict[str, Any]:
        """Get reconstructed context from lossless system.
        
        Args:
            max_tokens: Maximum tokens to include
            include_summaries: Whether to include summaries
            include_messages: Whether to include messages
            
        Returns:
            Assembled context
        """
        if not self.is_enabled():
            return {'error': 'Integration not enabled'}
        
        try:
            system = self._get_lossless_system()
            return system.get_context(
                session_id=self.session_id,
                max_tokens=max_tokens,
                include_summaries=include_summaries,
                include_messages=include_messages
            )
            
        except Exception as e:
            logger.error(f"Failed to get context from lossless system: {e}")
            return {'error': str(e)}
    
    def search(
        self,
        query: str,
        search_messages: bool = True,
        search_summaries: bool = True,
        search_files: bool = True,
        limit: int = 20
    ) -> Dict[str, Any]:
        """Search across all context types.
        
        Args:
            query: Search query
            search_messages: Search in messages
            search_summaries: Search in summaries
            search_files: Search in large files
            limit: Maximum results
            
        Returns:
            Search results from all sources
        """
        if not self.is_enabled():
            return {'error': 'Integration not enabled'}
        
        try:
            system = self._get_lossless_system()
            return system.search(
                session_id=self.session_id,
                query=query,
                search_messages=search_messages,
                search_summaries=search_summaries,
                search_files=search_files,
                limit=limit
            )
            
        except Exception as e:
            logger.error(f"Failed to search in lossless system: {e}")
            return {'error': str(e)}
    
    def describe_summary(self, summary_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed information about a summary.
        
        Args:
            summary_id: Summary ID to describe
            
        Returns:
            Summary details or None if not found
        """
        if not self.is_enabled():
            return None
        
        try:
            system = self._get_lossless_system()
            return system.describe_summary(summary_id)
            
        except Exception as e:
            logger.error(f"Failed to describe summary: {e}")
            return None
    
    def expand_summary(
        self,
        summary_id: str,
        max_depth: int = 10,
        include_content: bool = True
    ) -> Optional[Dict[str, Any]]:
        """Expand a summary to its sources.
        
        Args:
            summary_id: Summary ID to expand
            max_depth: Maximum depth to traverse
            include_content: Whether to include content
            
        Returns:
            Expanded summary or None if failed
        """
        if not self.is_enabled():
            return None
        
        try:
            system = self._get_lossless_system()
            return system.expand_summary(
                summary_id=summary_id,
                max_depth=max_depth,
                include_content=include_content
            )
            
        except Exception as e:
            logger.error(f"Failed to expand summary: {e}")
            return None
    
    def get_messages_from_summary(self, summary_id: str) -> List[Dict[str, Any]]:
        """Get all messages covered by a summary.
        
        Args:
            summary_id: Summary ID
            
        Returns:
            List of messages
        """
        if not self.is_enabled():
            return []
        
        try:
            system = self._get_lossless_system()
            return system.get_messages_from_summary(summary_id)
            
        except Exception as e:
            logger.error(f"Failed to get messages from summary: {e}")
            return []
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics for the current session.
        
        Returns:
            Session statistics
        """
        if not self.is_enabled():
            return {'error': 'Integration not enabled'}
        
        try:
            system = self._get_lossless_system()
            state = system.get_state(self.session_id)
            
            return {
                'session_id': self.session_id,
                'conversation_id': state.conversation_id,
                'message_count': state.message_count,
                'total_tokens': state.total_tokens,
                'summary_stats': state.summary_stats,
                'large_file_stats': state.large_file_stats
            }
            
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {'error': str(e)}
    
    def cleanup(self, days: int = 30) -> Dict[str, Any]:
        """Clean up old data.
        
        Args:
            days: Days threshold
            
        Returns:
            Cleanup results
        """
        if not self.is_enabled():
            return {'error': 'Integration not enabled'}
        
        try:
            system = self._get_lossless_system()
            return system.cleanup(days=days)
            
        except Exception as e:
            logger.error(f"Failed to cleanup: {e}")
            return {'error': str(e)}

# Global instance
_lossless_integration = None

def get_lossless_integration(session_id: str = None) -> LosslessContextIntegration:
    """Get or create global lossless integration instance.
    
    Args:
        session_id: Session ID (optional)
        
    Returns:
        LosslessContextIntegration instance
    """
    global _lossless_integration
    if _lossless_integration is None:
        _lossless_integration = LosslessContextIntegration(session_id)
    elif session_id and session_id != _lossless_integration.session_id:
        _lossless_integration.session_id = session_id
    return _lossless_integration

def enable_lossless_context(session_id: str) -> bool:
    """Enable lossless context integration for a session.
    
    Args:
        session_id: Session ID
        
    Returns:
        True if enabled successfully
    """
    integration = get_lossless_integration(session_id)
    return integration.enable()

def disable_lossless_context():
    """Disable lossless context integration."""
    integration = get_lossless_integration()
    integration.disable()
