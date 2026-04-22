"""
Lossless Context Error Handling - Error handling and logging for lossless context system.

Provides comprehensive error handling, logging, and retry mechanisms
for the lossless context system.
"""

import logging
import time
import traceback
from typing import Any, Callable, Dict, Optional, TypeVar, Union
from functools import wraps
from enum import Enum

logger = logging.getLogger(__name__)

T = TypeVar('T')

class LosslessError(Exception):
    """Base exception for lossless context system."""
    
    def __init__(self, message: str, error_code: str = None, details: Dict[str, Any] = None):
        super().__init__(message)
        self.error_code = error_code or "UNKNOWN_ERROR"
        self.details = details or {}
        self.timestamp = time.time()

class DatabaseError(LosslessError):
    """Database-related errors."""
    
    def __init__(self, message: str, details: Dict[str, Any] = None):
        super().__init__(message, error_code="DATABASE_ERROR", details=details)

class CacheError(LosslessError):
    """Cache-related errors."""
    
    def __init__(self, message: str, details: Dict[str, Any] = None):
        super().__init__(message, error_code="CACHE_ERROR", details=details)

class SummaryError(LosslessError):
    """Summary generation errors."""
    
    def __init__(self, message: str, details: Dict[str, Any] = None):
        super().__init__(message, error_code="SUMMARY_ERROR", details=details)

class SearchError(LosslessError):
    """Search-related errors."""
    
    def __init__(self, message: str, details: Dict[str, Any] = None):
        super().__init__(message, error_code="SEARCH_ERROR", details=details)

class ConfigurationError(LosslessError):
    """Configuration-related errors."""
    
    def __init__(self, message: str, details: Dict[str, Any] = None):
        super().__init__(message, error_code="CONFIG_ERROR", details=details)

class ErrorHandler:
    """Error handler for lossless context system."""
    
    def __init__(self):
        self._error_counts = {}
        self._last_errors = {}
        self._max_retries = 3
        self._retry_delay = 1.0  # seconds
    
    def handle_error(
        self,
        error: Exception,
        context: str = None,
        raise_error: bool = False,
        log_level: int = logging.ERROR
    ) -> Optional[Dict[str, Any]]:
        """Handle an error.
        
        Args:
            error: Exception that occurred
            context: Context where error occurred
            raise_error: Whether to re-raise the error
            log_level: Logging level
            
        Returns:
            Error information dict or None
        """
        error_type = type(error).__name__
        error_msg = str(error)
        
        # Update error counts
        self._error_counts[error_type] = self._error_counts.get(error_type, 0) + 1
        
        # Store last error
        self._last_errors[error_type] = {
            'message': error_msg,
            'context': context,
            'timestamp': time.time(),
            'traceback': traceback.format_exc()
        }
        
        # Log error
        log_msg = f"Lossless context error in {context or 'unknown'}: {error_type}: {error_msg}"
        logger.log(log_level, log_msg)
        
        # Create error info
        error_info = {
            'error_type': error_type,
            'error_message': error_msg,
            'context': context,
            'timestamp': time.time(),
            'count': self._error_counts[error_type]
        }
        
        # Add details if it's a LosslessError
        if isinstance(error, LosslessError):
            error_info.update({
                'error_code': error.error_code,
                'details': error.details
            })
        
        if raise_error:
            raise error
        
        return error_info
    
    def get_error_stats(self) -> Dict[str, Any]:
        """Get error statistics.
        
        Returns:
            Error statistics
        """
        return {
            'total_errors': sum(self._error_counts.values()),
            'error_counts': self._error_counts.copy(),
            'last_errors': self._last_errors.copy()
        }
    
    def clear_errors(self):
        """Clear error history."""
        self._error_counts.clear()
        self._last_errors.clear()
    
    def should_retry(self, error_type: str) -> bool:
        """Check if an error type should be retried.
        
        Args:
            error_type: Error type
            
        Returns:
            True if should retry
        """
        count = self._error_counts.get(error_type, 0)
        return count < self._max_retries
    
    def get_retry_delay(self, attempt: int = 1) -> float:
        """Get retry delay with exponential backoff.
        
        Args:
            attempt: Attempt number
            
        Returns:
            Delay in seconds
        """
        return self._retry_delay * (2 ** (attempt - 1))

# Global error handler
_error_handler = ErrorHandler()

def get_error_handler() -> ErrorHandler:
    """Get global error handler."""
    return _error_handler

def with_error_handling(
    context: str = None,
    raise_error: bool = False,
    log_level: int = logging.ERROR,
    default_return: Any = None
):
    """Decorator for error handling.
    
    Usage:
        @with_error_handling(context="my_function", raise_error=False)
        def my_function():
            ...
    
    Args:
        context: Context where error occurred
        raise_error: Whether to re-raise the error
        log_level: Logging level
        default_return: Default return value on error
        
    Returns:
        Decorated function
    """
    def decorator(func: Callable[..., T]) -> Callable[..., Union[T, Any]]:
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                error_handler = get_error_handler()
                error_info = error_handler.handle_error(
                    error=e,
                    context=context or func.__name__,
                    raise_error=raise_error,
                    log_level=log_level
                )
                return default_return
        return wrapper
    return decorator

def with_retry(
    max_retries: int = 3,
    retry_delay: float = 1.0,
    backoff_factor: float = 2.0,
    exceptions: tuple = (Exception,)
):
    """Decorator for retrying failed operations.
    
    Usage:
        @with_retry(max_retries=3, retry_delay=1.0)
        def my_function():
            ...
    
    Args:
        max_retries: Maximum number of retries
        retry_delay: Initial delay between retries
        backoff_factor: Backoff factor for exponential backoff
        exceptions: Exceptions to catch
        
    Returns:
        Decorated function
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    
                    if attempt == max_retries:
                        raise e
                    
                    delay = retry_delay * (backoff_factor ** attempt)
                    logger.warning(
                        f"Attempt {attempt + 1} failed for {func.__name__}: {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )
                    time.sleep(delay)
            
            raise last_exception
        return wrapper
    return decorator

def safe_execute(
    func: Callable[..., T],
    *args,
    context: str = None,
    default_return: Any = None,
    **kwargs
) -> Union[T, Any]:
    """Safely execute a function with error handling.
    
    Args:
        func: Function to execute
        *args: Function arguments
        context: Context where error occurred
        default_return: Default return value on error
        **kwargs: Function keyword arguments
        
    Returns:
        Function result or default_return on error
    """
    try:
        return func(*args, **kwargs)
    except Exception as e:
        error_handler = get_error_handler()
        error_handler.handle_error(
            error=e,
            context=context or func.__name__,
            raise_error=False
        )
        return default_return

def log_error_stats():
    """Log error statistics."""
    error_handler = get_error_handler()
    stats = error_handler.get_error_stats()
    
    logger.info("Lossless context error statistics:")
    logger.info(f"  Total errors: {stats['total_errors']}")
    
    if stats['error_counts']:
        logger.info("  Error counts:")
        for error_type, count in stats['error_counts'].items():
            logger.info(f"    {error_type}: {count}")
    
    if stats['last_errors']:
        logger.info("  Last errors:")
        for error_type, error_info in stats['last_errors'].items():
            logger.info(f"    {error_type}: {error_info['message']}")

# Example usage
"""
from agent.lossless_error_handling import (
    with_error_handling, with_retry, safe_execute,
    get_error_handler, DatabaseError, SummaryError
)

# Using decorator for error handling
@with_error_handling(context="my_function", raise_error=False)
def my_function():
    # Function that might raise an error
    pass

# Using decorator for retry
@with_retry(max_retries=3, retry_delay=1.0)
def my_retryable_function():
    # Function that might fail temporarily
    pass

# Using safe execute
result = safe_execute(
    my_function,
    arg1, arg2,
    context="my_context",
    default_return=None
)

# Getting error statistics
error_handler = get_error_handler()
stats = error_handler.get_error_stats()

# Logging error statistics
log_error_stats()
"""
