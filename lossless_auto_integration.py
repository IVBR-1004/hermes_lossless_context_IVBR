"""
Lossless Context Auto Integration - Automatic integration with Hermes Agent.

Provides automatic integration with Hermes Agent by hooking into the
message processing pipeline without requiring manual setup.
"""

import logging
import os
import time
from typing import Dict, Any, Optional, Callable
from functools import wraps

logger = logging.getLogger(__name__)

class LosslessAutoIntegration:
    """Automatic integration with Hermes Agent."""
    
    def __init__(self):
        self._enabled = False
        self._monitor = None
        self._hooks_installed = False
        self._original_functions = {}
        self._session_cache = {}
    
    def enable(self) -> bool:
        """Enable automatic integration.
        
        Returns:
            True if enabled successfully
        """
        try:
            # Check if lossless is enabled in config
            from agent.lossless_config import is_lossless_enabled
            if not is_lossless_enabled():
                logger.info("Lossless context is disabled in config")
                return False
            
            # Install hooks
            if not self._install_hooks():
                return False
            
            self._enabled = True
            logger.info("Lossless auto integration enabled")
            return True
            
        except Exception as e:
            logger.error(f"Failed to enable auto integration: {e}")
            return False
    
    def disable(self):
        """Disable automatic integration."""
        self._uninstall_hooks()
        self._enabled = False
        logger.info("Lossless auto integration disabled")
    
    def is_enabled(self) -> bool:
        """Check if auto integration is enabled."""
        return self._enabled
    
    def _install_hooks(self) -> bool:
        """Install hooks into Hermes Agent.
        
        Returns:
            True if hooks installed successfully
        """
        if self._hooks_installed:
            return True
        
        try:
            # Hook into run_agent.py
            self._hook_run_agent()
            
            # Hook into gateway/run.py
            self._hook_gateway()
            
            self._hooks_installed = True
            logger.info("Hooks installed successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to install hooks: {e}")
            return False
    
    def _uninstall_hooks(self):
        """Uninstall hooks from Hermes Agent."""
        if not self._hooks_installed:
            return
        
        # Restore original functions
        for func_path, original_func in self._original_functions.items():
            try:
                module_path, func_name = func_path.rsplit('.', 1)
                module = __import__(module_path, fromlist=[func_name])
                setattr(module, func_name, original_func)
            except Exception as e:
                logger.error(f"Failed to restore {func_path}: {e}")
        
        self._original_functions.clear()
        self._hooks_installed = False
        logger.info("Hooks uninstalled")
    
    def _hook_run_agent(self):
        """Hook into run_agent.py."""
        try:
            # Try to import run_agent
            import run_agent
            
            # Hook AIAgent.run_conversation if it exists
            if hasattr(run_agent, 'AIAgent'):
                original_run_conversation = run_agent.AIAgent.run_conversation
                
                @wraps(original_run_conversation)
                def hooked_run_conversation(self, *args, **kwargs):
                    # Get session ID
                    session_id = getattr(self, 'session_id', None)
                    if not session_id:
                        session_id = kwargs.get('session_id')
                    
                    # Enable lossless for this session
                    if session_id:
                        self._lossless_session_id = session_id
                        self._enable_lossless_for_session(session_id)
                    
                    # Get user message
                    user_message = None
                    if args and isinstance(args[0], str):
                        user_message = args[0]
                    elif 'message' in kwargs:
                        user_message = kwargs['message']
                    
                    # Store user message
                    if user_message and hasattr(self, '_lossless_session_id'):
                        self._store_lossless_message('user', user_message)
                    
                    # Call original method
                    result = original_run_conversation(self, *args, **kwargs)
                    
                    # Store assistant response
                    if result and hasattr(self, '_lossless_session_id'):
                        response = result.get('final_response') or result.get('response') or ''
                        if response:
                            self._store_lossless_message('assistant', response)
                    
                    return result
                
                # Add helper methods to AIAgent
                def _enable_lossless_for_session(self, session_id):
                    """Enable lossless for this session."""
                    try:
                        from agent.lossless_monitor import get_lossless_monitor
                        self._lossless_monitor = get_lossless_monitor()
                        self._lossless_monitor.enable(session_id)
                    except Exception as e:
                        logger.error(f"Failed to enable lossless: {e}")
                
                def _store_lossless_message(self, role, content):
                    """Store message in lossless system."""
                    try:
                        if hasattr(self, '_lossless_monitor') and self._lossless_monitor.is_enabled():
                            if role == 'user':
                                self._lossless_monitor.on_user_message(content)
                            else:
                                self._lossless_monitor.on_assistant_message(content)
                    except Exception as e:
                        logger.error(f"Failed to store lossless message: {e}")
                
                # Add methods to AIAgent
                run_agent.AIAgent._enable_lossless_for_session = _enable_lossless_for_session
                run_agent.AIAgent._store_lossless_message = _store_lossless_message
                
                # Replace method
                run_agent.AIAgent.run_conversation = hooked_run_conversation
                self._original_functions['run_agent.AIAgent.run_conversation'] = original_run_conversation
                
                logger.info("Hooked run_agent.AIAgent.run_conversation")
        
        except ImportError:
            logger.debug("run_agent not available for hooking")
        except Exception as e:
            logger.error(f"Failed to hook run_agent: {e}")
    
    def _hook_gateway(self):
        """Hook into gateway/run.py."""
        try:
            # Try to import gateway
            from gateway import run as gateway_run
            
            # Hook _handle_message_with_agent if it exists
            if hasattr(gateway_run, 'Gateway'):
                gateway_class = gateway_run.Gateway
                
                if hasattr(gateway_class, '_handle_message_with_agent'):
                    original_handle_message = gateway_class._handle_message_with_agent
                    
                    @wraps(original_handle_message)
                    async def hooked_handle_message(self, event, source, *args, **kwargs):
                        # Get session ID
                        session_entry = self.session_store.get_or_create_session(source)
                        session_id = session_entry.session_id
                        
                        # Enable lossless for this session
                        if session_id:
                            self._enable_lossless_for_gateway_session(session_id)
                        
                        # Call original method
                        result = await original_handle_message(self, event, source, *args, **kwargs)
                        
                        return result
                    
                    # Add helper method to Gateway
                    def _enable_lossless_for_gateway_session(self, session_id):
                        """Enable lossless for gateway session."""
                        try:
                            from agent.lossless_monitor import get_lossless_monitor
                            monitor = get_lossless_monitor()
                            monitor.enable(session_id)
                            self._lossless_monitor = monitor
                        except Exception as e:
                            logger.error(f"Failed to enable lossless for gateway: {e}")
                    
                    # Add method to Gateway
                    gateway_class._enable_lossless_for_gateway_session = _enable_lossless_for_gateway_session
                    
                    # Replace method
                    gateway_class._handle_message_with_agent = hooked_handle_message
                    self._original_functions['gateway.run.Gateway._handle_message_with_agent'] = original_handle_message
                    
                    logger.info("Hooked gateway.run.Gateway._handle_message_with_agent")
        
        except ImportError:
            logger.debug("gateway not available for hooking")
        except Exception as e:
            logger.error(f"Failed to hook gateway: {e}")
    
    def get_context_for_session(self, session_id: str, max_tokens: int = 50000) -> Dict[str, Any]:
        """Get context for a session.
        
        Args:
            session_id: Session ID
            max_tokens: Maximum tokens to include
            
        Returns:
            Context from lossless system
        """
        try:
            from agent.lossless_monitor import get_lossless_monitor
            monitor = get_lossless_monitor()
            
            # Enable if not already enabled
            if not monitor.is_enabled() or monitor.session_id != session_id:
                monitor.enable(session_id)
            
            return monitor.get_context(max_tokens=max_tokens)
            
        except Exception as e:
            logger.error(f"Failed to get context for session {session_id}: {e}")
            return {'error': str(e)}
    
    def search_for_session(self, session_id: str, query: str, limit: int = 10) -> Dict[str, Any]:
        """Search for a session.
        
        Args:
            session_id: Session ID
            query: Search query
            limit: Maximum results
            
        Returns:
            Search results from lossless system
        """
        try:
            from agent.lossless_monitor import get_lossless_monitor
            monitor = get_lossless_monitor()
            
            # Enable if not already enabled
            if not monitor.is_enabled() or monitor.session_id != session_id:
                monitor.enable(session_id)
            
            return monitor.search(query=query, limit=limit)
            
        except Exception as e:
            logger.error(f"Failed to search for session {session_id}: {e}")
            return {'error': str(e)}
    
    def get_stats_for_session(self, session_id: str) -> Dict[str, Any]:
        """Get statistics for a session.
        
        Args:
            session_id: Session ID
            
        Returns:
            Session statistics
        """
        try:
            from agent.lossless_monitor import get_lossless_monitor
            monitor = get_lossless_monitor()
            
            # Enable if not already enabled
            if not monitor.is_enabled() or monitor.session_id != session_id:
                monitor.enable(session_id)
            
            return monitor.get_stats()
            
        except Exception as e:
            logger.error(f"Failed to get stats for session {session_id}: {e}")
            return {'error': str(e)}

# Global instance
_auto_integration = None

def get_auto_integration() -> LosslessAutoIntegration:
    """Get or create global auto integration instance."""
    global _auto_integration
    if _auto_integration is None:
        _auto_integration = LosslessAutoIntegration()
    return _auto_integration

def enable_auto_integration() -> bool:
    """Enable automatic integration.
    
    Returns:
        True if enabled successfully
    """
    integration = get_auto_integration()
    return integration.enable()

def disable_auto_integration():
    """Disable automatic integration."""
    integration = get_auto_integration()
    integration.disable()

def is_auto_integration_enabled() -> bool:
    """Check if auto integration is enabled.
    
    Returns:
        True if enabled
    """
    integration = get_auto_integration()
    return integration.is_enabled()

# Auto-enable on import if configured
def _auto_enable_if_configured():
    """Auto-enable if configured."""
    try:
        from agent.lossless_config import is_lossless_enabled
        if is_lossless_enabled():
            enable_auto_integration()
    except Exception:
        pass

# Try to auto-enable
_auto_enable_if_configured()

# Example usage
"""
# The auto integration will automatically:
# 1. Hook into AIAgent.run_conversation
# 2. Hook into Gateway._handle_message_with_agent
# 3. Capture all messages and store them in lossless system
# 4. Provide context retrieval for any session

# You can also manually control it:

from agent.lossless_auto_integration import enable_auto_integration, disable_auto_integration

# Enable auto integration
enable_auto_integration()

# Disable auto integration
disable_auto_integration()

# Get context for a session
from agent.lossless_auto_integration import get_auto_integration
integration = get_auto_integration()
context = integration.get_context_for_session(session_id, max_tokens=50000)
"""
