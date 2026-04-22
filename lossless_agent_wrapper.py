"""
Lossless Context Agent Wrapper - Wraps AIAgent to automatically capture messages.

Provides a wrapper around the AIAgent class to automatically capture messages
and store them in the lossless context system without modifying core code.
"""

import logging
import time
from typing import Dict, Any, Optional, List, Callable
from functools import wraps

logger = logging.getLogger(__name__)

class LosslessAgentWrapper:
    """Wraps AIAgent to automatically capture messages."""
    
    def __init__(self, agent, session_id: str = None):
        """Initialize wrapper.
        
        Args:
            agent: AIAgent instance to wrap
            session_id: Session ID (optional)
        """
        self.agent = agent
        self.session_id = session_id or getattr(agent, 'session_id', None)
        self._monitor = None
        self._enabled = False
        self._original_methods = {}
    
    def enable(self) -> bool:
        """Enable lossless context capture.
        
        Returns:
            True if enabled successfully
        """
        if not self.session_id:
            logger.warning("Cannot enable lossless wrapper: no session_id")
            return False
        
        try:
            from agent.lossless_monitor import get_lossless_monitor
            self._monitor = get_lossless_monitor()
            self._monitor.enable(self.session_id)
            self._enabled = True
            
            # Wrap agent methods
            self._wrap_agent_methods()
            
            logger.info(f"Lossless agent wrapper enabled for session: {self.session_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to enable lossless wrapper: {e}")
            return False
    
    def disable(self):
        """Disable lossless context capture."""
        if self._monitor:
            self._monitor.disable()
        
        # Unwrap agent methods
        self._unwrap_agent_methods()
        
        self._enabled = False
        logger.info("Lossless agent wrapper disabled")
    
    def is_enabled(self) -> bool:
        """Check if wrapper is enabled."""
        return self._enabled and self._monitor is not None
    
    def _wrap_agent_methods(self):
        """Wrap agent methods to capture messages."""
        if not hasattr(self.agent, 'run_conversation'):
            return
        
        # Store original method
        self._original_methods['run_conversation'] = self.agent.run_conversation
        
        # Create wrapped method
        @wraps(self.agent.run_conversation)
        def wrapped_run_conversation(*args, **kwargs):
            # Capture user message from args/kwargs
            user_message = None
            if args and isinstance(args[0], str):
                user_message = args[0]
            elif 'message' in kwargs:
                user_message = kwargs['message']
            
            # Store user message
            if user_message and self.is_enabled():
                self._monitor.on_user_message(user_message)
            
            # Call original method
            result = self._original_methods['run_conversation'](*args, **kwargs)
            
            # Capture assistant response
            if result and self.is_enabled():
                response = result.get('final_response') or result.get('response') or ''
                if response:
                    self._monitor.on_assistant_message(response)
            
            return result
        
        # Replace method
        self.agent.run_conversation = wrapped_run_conversation
    
    def _unwrap_agent_methods(self):
        """Unwrap agent methods."""
        if 'run_conversation' in self._original_methods:
            self.agent.run_conversation = self._original_methods['run_conversation']
            del self._original_methods['run_conversation']
    
    def get_context(self, max_tokens: int = 50000) -> Dict[str, Any]:
        """Get context for next turn.
        
        Args:
            max_tokens: Maximum tokens to include
            
        Returns:
            Context from lossless system
        """
        if not self.is_enabled():
            return {'skipped': 'wrapper not enabled'}
        
        try:
            return self._monitor.get_context(max_tokens=max_tokens)
            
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
            return {'skipped': 'wrapper not enabled'}
        
        try:
            return self._monitor.search(query=query, limit=limit)
            
        except Exception as e:
            logger.error(f"Failed to search: {e}")
            return {'error': str(e)}
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics for the current session.
        
        Returns:
            Session statistics
        """
        if not self.is_enabled():
            return {'skipped': 'wrapper not enabled'}
        
        try:
            return self._monitor.get_stats()
            
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {'error': str(e)}
    
    def flush(self):
        """Manually flush message queue."""
        if self.is_enabled():
            self._monitor.flush()

# Global wrapper registry
_wrapped_agents = {}

def wrap_agent(agent, session_id: str = None) -> LosslessAgentWrapper:
    """Wrap an AIAgent instance for lossless context capture.
    
    Args:
        agent: AIAgent instance to wrap
        session_id: Session ID (optional)
        
    Returns:
        LosslessAgentWrapper instance
    """
    # Get agent ID
    agent_id = id(agent)
    
    # Check if already wrapped
    if agent_id in _wrapped_agents:
        return _wrapped_agents[agent_id]
    
    # Create wrapper
    wrapper = LosslessAgentWrapper(agent, session_id)
    _wrapped_agents[agent_id] = wrapper
    
    return wrapper

def unwrap_agent(agent):
    """Unwrap an AIAgent instance.
    
    Args:
        agent: AIAgent instance to unwrap
    """
    agent_id = id(agent)
    
    if agent_id in _wrapped_agents:
        wrapper = _wrapped_agents[agent_id]
        wrapper.disable()
        del _wrapped_agents[agent_id]

def get_wrapped_agent(agent) -> Optional[LosslessAgentWrapper]:
    """Get wrapper for an AIAgent instance.
    
    Args:
        agent: AIAgent instance
        
    Returns:
        LosslessAgentWrapper instance or None
    """
    agent_id = id(agent)
    return _wrapped_agents.get(agent_id)

def enable_lossless_for_agent(agent, session_id: str = None) -> bool:
    """Enable lossless context for an AIAgent instance.
    
    Args:
        agent: AIAgent instance
        session_id: Session ID (optional)
        
    Returns:
        True if enabled successfully
    """
    wrapper = wrap_agent(agent, session_id)
    return wrapper.enable()

def disable_lossless_for_agent(agent):
    """Disable lossless context for an AIAgent instance.
    
    Args:
        agent: AIAgent instance
    """
    unwrap_agent(agent)

# Example usage
"""
# In your agent code:

from agent.lossless_agent_wrapper import wrap_agent, enable_lossless_for_agent

# Wrap agent
wrapper = wrap_agent(agent, session_id="my_session")

# Enable lossless context
if wrapper.enable():
    # Agent will now automatically capture messages
    result = agent.run_conversation("Hello, how are you?")
    
    # Get context for next turn
    context = wrapper.get_context(max_tokens=50000)
    
    # Search for information
    results = wrapper.search("query", limit=10)
    
    # Get statistics
    stats = wrapper.get_stats()

# Or use the convenience function
enable_lossless_for_agent(agent, session_id="my_session")
"""
