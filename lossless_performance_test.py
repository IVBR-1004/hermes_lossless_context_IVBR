"""
Lossless Context Performance Tests - Performance and concurrency tests.

Provides comprehensive tests for the lossless context system including
performance tests, concurrency tests, and stress tests.
"""

import time
import threading
import asyncio
from typing import Dict, Any, List
import statistics

from agent.lossless_monitor import get_lossless_monitor, LosslessContextMonitor
from agent.lossless_cache import get_all_cache_stats, clear_all_caches
from agent.lossless_error_handling import get_error_handler

class PerformanceTest:
    """Performance tests for lossless context system."""
    
    def __init__(self, session_id: str = "perf_test"):
        self.session_id = session_id
        self.monitor = None
        self.results = {}
    
    def setup(self):
        """Setup test environment."""
        self.monitor = LosslessContextMonitor(self.session_id)
        self.monitor.enable()
        clear_all_caches()
        get_error_handler().clear_errors()
    
    def teardown(self):
        """Teardown test environment."""
        if self.monitor:
            self.monitor.disable()
        clear_all_caches()
    
    def test_message_storage_performance(self, num_messages: int = 100) -> Dict[str, Any]:
        """Test message storage performance.
        
        Args:
            num_messages: Number of messages to store
            
        Returns:
            Performance results
        """
        print(f"\\n📊 Testing message storage performance ({num_messages} messages)...")
        
        self.setup()
        
        try:
            # Generate test messages
            messages = []
            for i in range(num_messages):
                role = "user" if i % 2 == 0 else "assistant"
                content = f"Test message {i+1}: This is a test message for performance testing."
                messages.append((role, content))
            
            # Measure storage time
            start_time = time.time()
            
            for role, content in messages:
                if role == "user":
                    self.monitor.on_user_message(content)
                else:
                    self.monitor.on_assistant_message(content)
            
            # Flush any remaining messages
            self.monitor.flush()
            
            end_time = time.time()
            total_time = end_time - start_time
            
            # Calculate statistics
            messages_per_second = num_messages / total_time
            average_time_per_message = total_time / num_messages
            
            results = {
                'test': 'message_storage',
                'num_messages': num_messages,
                'total_time': total_time,
                'messages_per_second': messages_per_second,
                'average_time_per_message': average_time_per_message,
                'success': True
            }
            
            print(f"  ✅ Stored {num_messages} messages in {total_time:.2f}s")
            print(f"  📈 {messages_per_second:.1f} messages/second")
            print(f"  ⏱️  {average_time_per_message*1000:.2f}ms per message")
            
            return results
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            return {'test': 'message_storage', 'success': False, 'error': str(e)}
        
        finally:
            self.teardown()
    
    def test_search_performance(self, num_messages: int = 100, num_searches: int = 10) -> Dict[str, Any]:
        """Test search performance.
        
        Args:
            num_messages: Number of messages to store
            num_searches: Number of searches to perform
            
        Returns:
            Performance results
        """
        print(f"\\n📊 Testing search performance ({num_messages} messages, {num_searches} searches)...")
        
        self.setup()
        
        try:
            # Store test messages
            for i in range(num_messages):
                role = "user" if i % 2 == 0 else "assistant"
                content = f"Test message {i+1}: This is a test message for search testing. Keyword: {'Python' if i % 10 == 0 else 'test'}"
                
                if role == "user":
                    self.monitor.on_user_message(content)
                else:
                    self.monitor.on_assistant_message(content)
            
            self.monitor.flush()
            
            # Measure search time
            search_times = []
            
            for i in range(num_searches):
                query = "Python" if i % 2 == 0 else "test"
                
                start_time = time.time()
                results = self.monitor.search(query, limit=10)
                end_time = time.time()
                
                search_times.append(end_time - start_time)
            
            # Calculate statistics
            average_search_time = statistics.mean(search_times)
            min_search_time = min(search_times)
            max_search_time = max(search_times)
            
            results = {
                'test': 'search_performance',
                'num_messages': num_messages,
                'num_searches': num_searches,
                'average_search_time': average_search_time,
                'min_search_time': min_search_time,
                'max_search_time': max_search_time,
                'success': True
            }
            
            print(f"  ✅ Performed {num_searches} searches")
            print(f"  📈 Average: {average_search_time*1000:.2f}ms")
            print(f"  ⏱️  Min: {min_search_time*1000:.2f}ms, Max: {max_search_time*1000:.2f}ms")
            
            return results
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            return {'test': 'search_performance', 'success': False, 'error': str(e)}
        
        finally:
            self.teardown()
    
    def test_context_retrieval_performance(self, num_messages: int = 100, num_retrievals: int = 10) -> Dict[str, Any]:
        """Test context retrieval performance.
        
        Args:
            num_messages: Number of messages to store
            num_retrievals: Number of context retrievals to perform
            
        Returns:
            Performance results
        """
        print(f"\\n📊 Testing context retrieval performance ({num_messages} messages, {num_retrievals} retrievals)...")
        
        self.setup()
        
        try:
            # Store test messages
            for i in range(num_messages):
                role = "user" if i % 2 == 0 else "assistant"
                content = f"Test message {i+1}: This is a test message for context testing."
                
                if role == "user":
                    self.monitor.on_user_message(content)
                else:
                    self.monitor.on_assistant_message(content)
            
            self.monitor.flush()
            
            # Measure context retrieval time
            retrieval_times = []
            
            for i in range(num_retrievals):
                max_tokens = 1000 + (i * 100)
                
                start_time = time.time()
                context = self.monitor.get_context(max_tokens=max_tokens)
                end_time = time.time()
                
                retrieval_times.append(end_time - start_time)
            
            # Calculate statistics
            average_retrieval_time = statistics.mean(retrieval_times)
            min_retrieval_time = min(retrieval_times)
            max_retrieval_time = max(retrieval_times)
            
            results = {
                'test': 'context_retrieval',
                'num_messages': num_messages,
                'num_retrievals': num_retrievals,
                'average_retrieval_time': average_retrieval_time,
                'min_retrieval_time': min_retrieval_time,
                'max_retrieval_time': max_retrieval_time,
                'success': True
            }
            
            print(f"  ✅ Performed {num_retrievals} context retrievals")
            print(f"  📈 Average: {average_retrieval_time*1000:.2f}ms")
            print(f"  ⏱️  Min: {min_retrieval_time*1000:.2f}ms, Max: {max_retrieval_time*1000:.2f}ms")
            
            return results
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            return {'test': 'context_retrieval', 'success': False, 'error': str(e)}
        
        finally:
            self.teardown()

class ConcurrencyTest:
    """Concurrency tests for lossless context system."""
    
    def __init__(self, session_id: str = "concurrency_test"):
        self.session_id = session_id
        self.monitor = None
        self.results = {}
        self.errors = []
        self.lock = threading.Lock()
    
    def setup(self):
        """Setup test environment."""
        self.monitor = LosslessContextMonitor(self.session_id)
        self.monitor.enable()
        clear_all_caches()
        get_error_handler().clear_errors()
        self.errors = []
    
    def teardown(self):
        """Teardown test environment."""
        if self.monitor:
            self.monitor.disable()
        clear_all_caches()
    
    def _worker(self, worker_id: int, num_messages: int):
        """Worker function for concurrent testing.
        
        Args:
            worker_id: Worker ID
            num_messages: Number of messages to process
        """
        try:
            for i in range(num_messages):
                role = "user" if i % 2 == 0 else "assistant"
                content = f"Worker {worker_id}, Message {i+1}: Concurrent test message."
                
                if role == "user":
                    success = self.monitor.on_user_message(content)
                else:
                    success = self.monitor.on_assistant_message(content)
                
                if not success:
                    with self.lock:
                        self.errors.append(f"Worker {worker_id}, Message {i+1}: Failed to store")
        
        except Exception as e:
            with self.lock:
                self.errors.append(f"Worker {worker_id}: {str(e)}")
    
    def test_concurrent_storage(self, num_workers: int = 5, messages_per_worker: int = 20) -> Dict[str, Any]:
        """Test concurrent message storage.
        
        Args:
            num_workers: Number of concurrent workers
            messages_per_worker: Messages per worker
            
        Returns:
            Test results
        """
        print(f"\\n📊 Testing concurrent storage ({num_workers} workers, {messages_per_worker} messages each)...")
        
        self.setup()
        
        try:
            # Create and start workers
            threads = []
            start_time = time.time()
            
            for i in range(num_workers):
                thread = threading.Thread(
                    target=self._worker,
                    args=(i, messages_per_worker)
                )
                threads.append(thread)
                thread.start()
            
            # Wait for all workers to complete
            for thread in threads:
                thread.join()
            
            # Flush any remaining messages
            self.monitor.flush()
            
            end_time = time.time()
            total_time = end_time - start_time
            
            # Get final statistics
            stats = self.monitor.get_stats()
            
            results = {
                'test': 'concurrent_storage',
                'num_workers': num_workers,
                'messages_per_worker': messages_per_worker,
                'total_messages': num_workers * messages_per_worker,
                'total_time': total_time,
                'messages_per_second': (num_workers * messages_per_worker) / total_time,
                'errors': len(self.errors),
                'final_message_count': stats.get('message_count', 0),
                'success': len(self.errors) == 0
            }
            
            if len(self.errors) == 0:
                print(f"  ✅ All {num_workers * messages_per_worker} messages stored successfully")
                print(f"  📈 {results['messages_per_second']:.1f} messages/second")
                print(f"  ⏱️  Total time: {total_time:.2f}s")
            else:
                print(f"  ⚠️  {len(self.errors)} errors occurred")
                for error in self.errors[:5]:  # Show first 5 errors
                    print(f"    - {error}")
            
            return results
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            return {'test': 'concurrent_storage', 'success': False, 'error': str(e)}
        
        finally:
            self.teardown()
    
    def test_concurrent_search(self, num_messages: int = 100, num_searchers: int = 5, searches_per_searcher: int = 10) -> Dict[str, Any]:
        """Test concurrent search operations.
        
        Args:
            num_messages: Number of messages to store
            num_searchers: Number of concurrent searchers
            searches_per_searcher: Searches per searcher
            
        Returns:
            Test results
        """
        print(f"\\n📊 Testing concurrent search ({num_messages} messages, {num_searchers} searchers)...")
        
        self.setup()
        
        try:
            # Store test messages
            for i in range(num_messages):
                role = "user" if i % 2 == 0 else "assistant"
                content = f"Test message {i+1}: This is a test message for concurrent search testing. Keyword: {'Python' if i % 10 == 0 else 'test'}"
                
                if role == "user":
                    self.monitor.on_user_message(content)
                else:
                    self.monitor.on_assistant_message(content)
            
            self.monitor.flush()
            
            # Search worker function
            def search_worker(worker_id: int):
                try:
                    for i in range(searches_per_searcher):
                        query = "Python" if i % 2 == 0 else "test"
                        results = self.monitor.search(query, limit=10)
                        
                        if 'error' in results:
                            with self.lock:
                                self.errors.append(f"Searcher {worker_id}, Search {i+1}: {results['error']}")
                
                except Exception as e:
                    with self.lock:
                        self.errors.append(f"Searcher {worker_id}: {str(e)}")
            
            # Create and start searchers
            threads = []
            start_time = time.time()
            
            for i in range(num_searchers):
                thread = threading.Thread(
                    target=search_worker,
                    args=(i,)
                )
                threads.append(thread)
                thread.start()
            
            # Wait for all searchers to complete
            for thread in threads:
                thread.join()
            
            end_time = time.time()
            total_time = end_time - start_time
            
            results = {
                'test': 'concurrent_search',
                'num_messages': num_messages,
                'num_searchers': num_searchers,
                'searches_per_searcher': searches_per_searcher,
                'total_searches': num_searchers * searches_per_searcher,
                'total_time': total_time,
                'searches_per_second': (num_searchers * searches_per_searcher) / total_time,
                'errors': len(self.errors),
                'success': len(self.errors) == 0
            }
            
            if len(self.errors) == 0:
                print(f"  ✅ All {num_searchers * searches_per_searcher} searches completed successfully")
                print(f"  📈 {results['searches_per_second']:.1f} searches/second")
                print(f"  ⏱️  Total time: {total_time:.2f}s")
            else:
                print(f"  ⚠️  {len(self.errors)} errors occurred")
                for error in self.errors[:5]:  # Show first 5 errors
                    print(f"    - {error}")
            
            return results
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            return {'test': 'concurrent_search', 'success': False, 'error': str(e)}
        
        finally:
            self.teardown()

def run_all_tests():
    """Run all performance and concurrency tests."""
    print("🧪 Running all lossless context tests...")
    print("=" * 60)
    
    results = []
    
    # Performance tests
    perf_test = PerformanceTest()
    
    results.append(perf_test.test_message_storage_performance(100))
    results.append(perf_test.test_search_performance(100, 10))
    results.append(perf_test.test_context_retrieval_performance(100, 10))
    
    # Concurrency tests
    conc_test = ConcurrencyTest()
    
    results.append(conc_test.test_concurrent_storage(5, 20))
    results.append(conc_test.test_concurrent_search(100, 5, 10))
    
    # Summary
    print("\\n" + "=" * 60)
    print("📊 Test Summary:")
    
    successful_tests = sum(1 for r in results if r.get('success', False))
    total_tests = len(results)
    
    print(f"  ✅ {successful_tests}/{total_tests} tests passed")
    
    for result in results:
        test_name = result.get('test', 'unknown')
        success = result.get('success', False)
        status = "✅" if success else "❌"
        print(f"  {status} {test_name}")
    
    return results

if __name__ == "__main__":
    run_all_tests()
