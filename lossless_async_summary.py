"""
Lossless Async Summary - Asynchronous summary generation for better performance.

Provides asynchronous summary generation to improve performance by not blocking
the main thread during LLM calls.
"""

import logging
import threading
import queue
import time
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

class SummaryTaskStatus(Enum):
    """Summary task status."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class SummaryTask:
    """Summary generation task."""
    task_id: str
    conversation_id: int
    message_ids: List[int]
    session_id: str
    status: SummaryTaskStatus = SummaryTaskStatus.PENDING
    created_at: float = 0.0
    completed_at: float = 0.0
    summary_id: Optional[str] = None
    error: Optional[str] = None
    
    def __post_init__(self):
        if self.created_at == 0.0:
            self.created_at = time.time()

class AsyncSummaryGenerator:
    """Asynchronous summary generator."""
    
    def __init__(self, max_workers: int = 2):
        """Initialize async summary generator.
        
        Args:
            max_workers: Maximum number of worker threads
        """
        self.max_workers = max_workers
        self._task_queue = queue.Queue()
        self._workers = []
        self._running = False
        self._dag_manager = None
        self._task_registry = {}
        self._lock = threading.RLock()
    
    def _get_dag_manager(self):
        """Lazy load DAG manager."""
        if self._dag_manager is None:
            from agent.dag_summary import get_dag_manager
            self._dag_manager = get_dag_manager()
        return self._dag_manager
    
    def start(self):
        """Start worker threads."""
        if self._running:
            return
        
        self._running = True
        
        for i in range(self.max_workers):
            worker = threading.Thread(
                target=self._worker_loop,
                name=f"summary-worker-{i}",
                daemon=True
            )
            worker.start()
            self._workers.append(worker)
        
        logger.info(f"Started {self.max_workers} summary worker threads")
    
    def stop(self):
        """Stop worker threads."""
        self._running = False
        
        # Signal workers to stop
        for _ in range(self.max_workers):
            self._task_queue.put(None)
        
        # Wait for workers to finish
        for worker in self._workers:
            worker.join(timeout=5.0)
        
        self._workers.clear()
        logger.info("Stopped summary worker threads")
    
    def _worker_loop(self):
        """Worker thread main loop."""
        while self._running:
            try:
                # Get task from queue
                task = self._task_queue.get(timeout=1.0)
                
                if task is None:
                    # Stop signal
                    break
                
                # Process task
                self._process_task(task)
                
                # Mark task as done
                self._task_queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Worker error: {e}")
    
    def _process_task(self, task: SummaryTask):
        """Process a summary task.
        
        Args:
            task: Summary task to process
        """
        try:
            # Update task status
            with self._lock:
                task.status = SummaryTaskStatus.PROCESSING
                self._task_registry[task.task_id] = task
            
            # Generate summary
            dag_manager = self._get_dag_manager()
            summary_id = dag_manager.create_leaf_summary(
                conversation_id=task.conversation_id,
                message_ids=task.message_ids,
                session_id=task.session_id
            )
            
            # Update task status
            with self._lock:
                task.status = SummaryTaskStatus.COMPLETED
                task.completed_at = time.time()
                task.summary_id = summary_id
                self._task_registry[task.task_id] = task
            
            logger.debug(f"Summary task {task.task_id} completed: {summary_id}")
            
        except Exception as e:
            # Update task status
            with self._lock:
                task.status = SummaryTaskStatus.FAILED
                task.error = str(e)
                self._task_registry[task.task_id] = task
            
            logger.error(f"Summary task {task.task_id} failed: {e}")
    
    def submit_task(
        self,
        conversation_id: int,
        message_ids: List[int],
        session_id: str = None
    ) -> str:
        """Submit a summary generation task.
        
        Args:
            conversation_id: Conversation ID
            message_ids: List of message IDs
            session_id: Session ID (optional)
            
        Returns:
            Task ID
        """
        import hashlib
        import json
        
        # Generate task ID
        task_data = {
            'conversation_id': conversation_id,
            'message_ids': sorted(message_ids),
            'session_id': session_id
        }
        task_id = hashlib.sha256(
            json.dumps(task_data, sort_keys=True).encode()
        ).hexdigest()[:16]
        
        # Check if task already exists
        with self._lock:
            if task_id in self._task_registry:
                existing_task = self._task_registry[task_id]
                if existing_task.status in (SummaryTaskStatus.PENDING, SummaryTaskStatus.PROCESSING):
                    return task_id
        
        # Create task
        task = SummaryTask(
            task_id=task_id,
            conversation_id=conversation_id,
            message_ids=message_ids,
            session_id=session_id
        )
        
        # Add to registry
        with self._lock:
            self._task_registry[task_id] = task
        
        # Add to queue
        self._task_queue.put(task)
        
        logger.debug(f"Submitted summary task {task_id}")
        return task_id
    
    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get task status.
        
        Args:
            task_id: Task ID
            
        Returns:
            Task status or None if not found
        """
        with self._lock:
            task = self._task_registry.get(task_id)
            if not task:
                return None
            
            return {
                'task_id': task.task_id,
                'status': task.status.value,
                'created_at': task.created_at,
                'completed_at': task.completed_at,
                'summary_id': task.summary_id,
                'error': task.error
            }
    
    def get_pending_tasks(self) -> List[Dict[str, Any]]:
        """Get pending tasks.
        
        Returns:
            List of pending tasks
        """
        with self._lock:
            return [
                {
                    'task_id': task.task_id,
                    'conversation_id': task.conversation_id,
                    'message_count': len(task.message_ids),
                    'created_at': task.created_at
                }
                for task in self._task_registry.values()
                if task.status == SummaryTaskStatus.PENDING
            ]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get generator statistics.
        
        Returns:
            Generator statistics
        """
        with self._lock:
            total_tasks = len(self._task_registry)
            completed_tasks = sum(
                1 for task in self._task_registry.values()
                if task.status == SummaryTaskStatus.COMPLETED
            )
            failed_tasks = sum(
                1 for task in self._task_registry.values()
                if task.status == SummaryTaskStatus.FAILED
            )
            pending_tasks = sum(
                1 for task in self._task_registry.values()
                if task.status == SummaryTaskStatus.PENDING
            )
            processing_tasks = sum(
                1 for task in self._task_registry.values()
                if task.status == SummaryTaskStatus.PROCESSING
            )
            
            return {
                'running': self._running,
                'max_workers': self.max_workers,
                'queue_size': self._task_queue.qsize(),
                'total_tasks': total_tasks,
                'completed_tasks': completed_tasks,
                'failed_tasks': failed_tasks,
                'pending_tasks': pending_tasks,
                'processing_tasks': processing_tasks,
                'success_rate': completed_tasks / total_tasks if total_tasks > 0 else 0
            }

# Global instance
_async_generator = None

def get_async_summary_generator() -> AsyncSummaryGenerator:
    """Get or create global async summary generator instance."""
    global _async_generator
    if _async_generator is None:
        _async_generator = AsyncSummaryGenerator(max_workers=2)
        _async_generator.start()
    return _async_generator

def submit_summary_task(
    conversation_id: int,
    message_ids: List[int],
    session_id: str = None
) -> str:
    """Submit a summary generation task.
    
    Args:
        conversation_id: Conversation ID
        message_ids: List of message IDs
        session_id: Session ID (optional)
        
    Returns:
        Task ID
    """
    generator = get_async_summary_generator()
    return generator.submit_task(conversation_id, message_ids, session_id)

def get_summary_task_status(task_id: str) -> Optional[Dict[str, Any]]:
    """Get task status.
    
    Args:
        task_id: Task ID
        
    Returns:
        Task status or None if not found
    """
    generator = get_async_summary_generator()
    return generator.get_task_status(task_id)

def get_async_summary_stats() -> Dict[str, Any]:
    """Get async summary generator statistics.
    
    Returns:
        Generator statistics
    """
    generator = get_async_summary_generator()
    return generator.get_stats()

# Example usage
"""
# In your code:

from agent.lossless_async_summary import submit_summary_task, get_summary_task_status

# Submit summary task
task_id = submit_summary_task(
    conversation_id=1,
    message_ids=[1, 2, 3, 4, 5],
    session_id="my_session"
)

# Check task status
status = get_summary_task_status(task_id)
print(f"Task status: {status['status']}")

# Or use the generator directly
from agent.lossless_async_summary import get_async_summary_generator

generator = get_async_summary_generator()
stats = generator.get_stats()
print(f"Generator stats: {stats}")
"""
