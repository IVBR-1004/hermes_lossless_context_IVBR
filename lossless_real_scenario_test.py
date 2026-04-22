"""
Lossless Real Scenario Tests - Real-world scenario tests.

Provides realistic tests that simulate real conversation scenarios
to validate the lossless context system in production-like conditions.
"""

import time
import random
from typing import List, Dict, Any, Tuple
from agent.lossless_monitor import get_lossless_monitor
from agent.lossless_cache import get_all_cache_stats, clear_all_caches
from agent.lossless_error_handling import get_error_handler

class RealScenarioTest:
    """Real-world scenario tests."""
    
    def __init__(self, session_id: str = "real_scenario_test"):
        self.session_id = session_id
        self.monitor = None
        self.results = {}
    
    def setup(self):
        """Setup test environment."""
        self.monitor = get_lossless_monitor()
        self.monitor.enable(self.session_id)
        clear_all_caches()
        get_error_handler().clear_errors()
    
    def teardown(self):
        """Teardown test environment."""
        if self.monitor:
            self.monitor.disable()
        clear_all_caches()
    
    def test_customer_support_conversation(self) -> Dict[str, Any]:
        """Test customer support conversation scenario.
        
        Returns:
            Test results
        """
        print("\\n📞 Testing customer support conversation...")
        
        self.setup()
        
        try:
            # Simulate customer support conversation
            conversation = [
                ("user", "Hi, I'm having trouble with my order #12345"),
                ("assistant", "Hello! I'm sorry to hear you're having trouble. Let me look up your order #12345 for you."),
                ("user", "The delivery was supposed to arrive yesterday but I haven't received it yet"),
                ("assistant", "I can see that your order was shipped on April 20th with standard shipping. Let me check the tracking information for you."),
                ("user", "Yes, please check. I need it urgently"),
                ("assistant", "I understand the urgency. According to the tracking, your package is currently at the local distribution center and should be delivered today."),
                ("user", "That's good to hear. Can you also check if there's any way to expedite the delivery?"),
                ("assistant", "Unfortunately, once a package is in transit, we cannot change the delivery speed. However, I can see that it's already out for delivery today."),
                ("user", "Okay, thank you. What about the return policy? I might want to return some items"),
                ("assistant", "Our return policy allows returns within 30 days of delivery. You can initiate a return through your account or contact us for assistance."),
                ("user", "Perfect. Can you also help me with another issue? I want to change my delivery address for future orders"),
                ("assistant", "Of course! I can help you update your default delivery address. You can do this in your account settings or I can assist you with that now."),
                ("user", "Let me do it myself. Thanks for your help!"),
                ("assistant", "You're welcome! If you have any other questions, feel free to reach out. Have a great day!")
            ]
            
            # Store conversation
            start_time = time.time()
            
            for role, content in conversation:
                if role == "user":
                    self.monitor.on_user_message(content)
                else:
                    self.monitor.on_assistant_message(content)
            
            self.monitor.flush()
            end_time = time.time()
            
            # Test search for order information
            search_results = self.monitor.search("order #12345", limit=5)
            
            # Test search for return policy
            return_results = self.monitor.search("return policy", limit=5)
            
            # Test context retrieval
            context = self.monitor.get_context(max_tokens=5000)
            
            # Get statistics
            stats = self.monitor.get_stats()
            
            results = {
                'test': 'customer_support',
                'num_messages': len(conversation),
                'storage_time': end_time - start_time,
                'search_results': len(search_results.get('messages', [])),
                'return_results': len(return_results.get('messages', [])),
                'context_items': len(context.get('items', [])),
                'final_stats': stats,
                'success': True
            }
            
            print(f"  ✅ Stored {len(conversation)} messages in {end_time - start_time:.2f}s")
            print(f"  🔍 Found {len(search_results.get('messages', []))} results for 'order #12345'")
            print(f"  🔍 Found {len(return_results.get('messages', []))} results for 'return policy'")
            print(f"  📄 Retrieved {len(context.get('items', []))} context items")
            
            return results
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            return {'test': 'customer_support', 'success': False, 'error': str(e)}
        
        finally:
            self.teardown()
    
    def test_technical_discussion(self) -> Dict[str, Any]:
        """Test technical discussion scenario.
        
        Returns:
            Test results
        """
        print("\\n💻 Testing technical discussion...")
        
        self.setup()
        
        try:
            # Simulate technical discussion
            conversation = [
                ("user", "I'm building a REST API with Python and Flask. Can you help me with authentication?"),
                ("assistant", "Of course! For Flask REST APIs, I recommend using Flask-JWT-Extended for JWT-based authentication. It's well-maintained and easy to use."),
                ("user", "How do I set it up?"),
                ("assistant", "First, install it with pip: `pip install flask-jwt-extended`. Then configure it in your Flask app:"),
                ("user", "Can you show me a complete example?"),
                ("assistant", "Here's a complete example:\n\n```python\nfrom flask import Flask, jsonify, request\nfrom flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity\n\napp = Flask(__name__)\napp.config['JWT_SECRET_KEY'] = 'your-secret-key'\njwt = JWTManager(app)\n\n@app.route('/login', methods=['POST'])\ndef login():\n    username = request.json.get('username', None)\n    password = request.json.get('password', None)\n    if username != 'test' or password != 'test':\n        return jsonify({'msg': 'Bad username or password'}), 401\n    access_token = create_access_token(identity=username)\n    return jsonify(access_token=access_token)\n\n@app.route('/protected', methods=['GET'])\n@jwt_required()\ndef protected():\n    current_user = get_jwt_identity()\n    return jsonify(logged_in_as=current_user), 200\n```"),
                ("user", "That's helpful! What about error handling?"),
                ("assistant", "Flask-JWT-Extended provides built-in error handling. You can customize it like this:\n\n```python\n@jwt.expired_token_loader\ndef expired_token_callback(jwt_header, jwt_payload):\n    return jsonify({'msg': 'Token has expired'}), 401\n\n@jwt.invalid_token_loader\ndef invalid_token_callback(error):\n    return jsonify({'msg': 'Invalid token'}), 401\n```"),
                ("user", "Great! How do I test this API?"),
                ("assistant", "You can use tools like Postman or curl. Here are some examples:\n\n```bash\n# Login\ncurl -X POST http://localhost:5000/login \\\n  -H 'Content-Type: application/json' \\\n  -d '{\"username\":\"test\",\"password\":\"test\"}'\n\n# Access protected endpoint\ncurl -X GET http://localhost:5000/protected \\\n  -H 'Authorization: Bearer <your-token>'\n```"),
                ("user", "Perfect! One more question: how do I handle token refresh?"),
                ("assistant", "Flask-JWT-Extended supports refresh tokens. Here's how to implement it:\n\n```python\n@app.route('/refresh', methods=['POST'])\n@jwt_required(refresh=True)\ndef refresh():\n    current_user = get_jwt_identity()\n    new_token = create_access_token(identity=current_user)\n    return jsonify(access_token=new_token)\n```\n\nThe client should store both access and refresh tokens. When the access token expires, use the refresh token to get a new one without requiring the user to login again."),
                ("user", "That's exactly what I needed. Thank you so much!"),
                ("assistant", "You're welcome! Let me know if you have any other questions about Flask or JWT authentication.")
            ]
            
            # Store conversation
            start_time = time.time()
            
            for role, content in conversation:
                if role == "user":
                    self.monitor.on_user_message(content)
                else:
                    self.monitor.on_assistant_message(content)
            
            self.monitor.flush()
            end_time = time.time()
            
            # Test search for authentication
            auth_results = self.monitor.search("authentication", limit=5)
            
            # Test search for JWT
            jwt_results = self.monitor.search("JWT", limit=5)
            
            # Test search for error handling
            error_results = self.monitor.search("error handling", limit=5)
            
            # Test context retrieval
            context = self.monitor.get_context(max_tokens=10000)
            
            # Get statistics
            stats = self.monitor.get_stats()
            
            results = {
                'test': 'technical_discussion',
                'num_messages': len(conversation),
                'storage_time': end_time - start_time,
                'auth_results': len(auth_results.get('messages', [])),
                'jwt_results': len(jwt_results.get('messages', [])),
                'error_results': len(error_results.get('messages', [])),
                'context_items': len(context.get('items', [])),
                'final_stats': stats,
                'success': True
            }
            
            print(f"  ✅ Stored {len(conversation)} messages in {end_time - start_time:.2f}s")
            print(f"  🔍 Found {len(auth_results.get('messages', []))} results for 'authentication'")
            print(f"  🔍 Found {len(jwt_results.get('messages', []))} results for 'JWT'")
            print(f"  🔍 Found {len(error_results.get('messages', []))} results for 'error handling'")
            print(f"  📄 Retrieved {len(context.get('items', []))} context items")
            
            return results
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            return {'test': 'technical_discussion', 'success': False, 'error': str(e)}
        
        finally:
            self.teardown()
    
    def test_long_running_conversation(self, num_messages: int = 50) -> Dict[str, Any]:
        """Test long-running conversation scenario.
        
        Args:
            num_messages: Number of messages to simulate
            
        Returns:
            Test results
        """
        print(f"\\n🔄 Testing long-running conversation ({num_messages} messages)...")
        
        self.setup()
        
        try:
            # Generate realistic conversation
            conversation = self._generate_long_conversation(num_messages)
            
            # Store conversation
            start_time = time.time()
            
            for role, content in conversation:
                if role == "user":
                    self.monitor.on_user_message(content)
                else:
                    self.monitor.on_assistant_message(content)
            
            self.monitor.flush()
            end_time = time.time()
            
            # Test various searches
            search_queries = ["Python", "database", "API", "error", "performance"]
            search_results = {}
            
            for query in search_queries:
                results = self.monitor.search(query, limit=5)
                search_results[query] = len(results.get('messages', []))
            
            # Test context retrieval at different token limits
            context_results = {}
            for max_tokens in [1000, 5000, 10000]:
                context = self.monitor.get_context(max_tokens=max_tokens)
                context_results[max_tokens] = len(context.get('items', []))
            
            # Get statistics
            stats = self.monitor.get_stats()
            
            results = {
                'test': 'long_running',
                'num_messages': num_messages,
                'storage_time': end_time - start_time,
                'messages_per_second': num_messages / (end_time - start_time),
                'search_results': search_results,
                'context_results': context_results,
                'final_stats': stats,
                'success': True
            }
            
            print(f"  ✅ Stored {num_messages} messages in {end_time - start_time:.2f}s")
            print(f"  📈 {num_messages / (end_time - start_time):.1f} messages/second")
            print(f"  🔍 Search results: {search_results}")
            print(f"  📄 Context items: {context_results}")
            
            return results
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            return {'test': 'long_running', 'success': False, 'error': str(e)}
        
        finally:
            self.teardown()
    
    def _generate_long_conversation(self, num_messages: int) -> List[Tuple[str, str]]:
        """Generate a long conversation.
        
        Args:
            num_messages: Number of messages to generate
            
        Returns:
            List of (role, content) tuples
        """
        conversation = []
        
        # Topics for conversation
        topics = [
            "Python programming",
            "database design",
            "API development",
            "error handling",
            "performance optimization",
            "testing strategies",
            "deployment",
            "monitoring",
            "security",
            "documentation"
        ]
        
        # User questions
        user_questions = [
            "How do I {}?",
            "Can you explain {}?",
            "What's the best way to {}?",
            "I'm having trouble with {}. Can you help?",
            "What are the best practices for {}?",
            "How do I optimize {}?",
            "What tools should I use for {}?",
            "Can you give me an example of {}?",
            "What are common mistakes with {}?",
            "How do I debug {}?"
        ]
        
        # Assistant responses
        assistant_responses = [
            "Great question! Here's how to {}:",
            "Let me explain {} for you.",
            "The best way to {} is:",
            "I can help you with {}. Here's what you need to do:",
            "Here are the best practices for {}:",
            "To optimize {}, follow these steps:",
            "For {}, I recommend these tools:",
            "Here's an example of {}:",
            "Common mistakes with {} include:",
            "To debug {}, use these techniques:"
        ]
        
        for i in range(num_messages):
            if i % 2 == 0:
                # User message
                topic = random.choice(topics)
                question = random.choice(user_questions)
                content = question.format(topic)
                conversation.append(("user", content))
            else:
                # Assistant message
                topic = random.choice(topics)
                response = random.choice(assistant_responses)
                content = response.format(topic) + f" This is response {i+1} with detailed information about {topic}."
                conversation.append(("assistant", content))
        
        return conversation
    
    def test_concurrent_conversations(self, num_conversations: int = 3, messages_per_conversation: int = 10) -> Dict[str, Any]:
        """Test concurrent conversations.
        
        Args:
            num_conversations: Number of concurrent conversations
            messages_per_conversation: Messages per conversation
            
        Returns:
            Test results
        """
        print(f"\\n🔀 Testing concurrent conversations ({num_conversations} conversations)...")
        
        self.setup()
        
        try:
            import threading
            
            results = []
            errors = []
            lock = threading.Lock()
            
            def conversation_worker(conv_id: int):
                """Worker for a single conversation."""
                try:
                    # Create monitor for this conversation
                    from agent.lossless_monitor import LosslessContextMonitor
                    monitor = LosslessContextMonitor(f"conv_{conv_id}")
                    monitor.enable()
                    
                    # Generate conversation
                    for i in range(messages_per_conversation):
                        role = "user" if i % 2 == 0 else "assistant"
                        content = f"Conversation {conv_id}, Message {i+1}: Test content for concurrent testing."
                        
                        if role == "user":
                            monitor.on_user_message(content)
                        else:
                            monitor.on_assistant_message(content)
                    
                    monitor.flush()
                    
                    # Get stats
                    stats = monitor.get_stats()
                    
                    with lock:
                        results.append({
                            'conversation_id': conv_id,
                            'message_count': stats.get('message_count', 0),
                            'success': True
                        })
                    
                    monitor.disable()
                    
                except Exception as e:
                    with lock:
                        errors.append({
                            'conversation_id': conv_id,
                            'error': str(e)
                        })
            
            # Start threads
            threads = []
            start_time = time.time()
            
            for i in range(num_conversations):
                thread = threading.Thread(target=conversation_worker, args=(i,))
                threads.append(thread)
                thread.start()
            
            # Wait for all threads
            for thread in threads:
                thread.join()
            
            end_time = time.time()
            
            test_results = {
                'test': 'concurrent_conversations',
                'num_conversations': num_conversations,
                'messages_per_conversation': messages_per_conversation,
                'total_messages': num_conversations * messages_per_conversation,
                'total_time': end_time - start_time,
                'successful_conversations': len(results),
                'failed_conversations': len(errors),
                'errors': errors,
                'success': len(errors) == 0
            }
            
            if len(errors) == 0:
                print(f"  ✅ All {num_conversations} conversations completed successfully")
                print(f"  📈 {num_conversations * messages_per_conversation} total messages in {end_time - start_time:.2f}s")
            else:
                print(f"  ⚠️  {len(errors)} conversations failed")
                for error in errors[:3]:
                    print(f"    - Conversation {error['conversation_id']}: {error['error']}")
            
            return test_results
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            return {'test': 'concurrent_conversations', 'success': False, 'error': str(e)}
        
        finally:
            self.teardown()

def run_all_scenario_tests():
    """Run all real scenario tests."""
    print("🧪 Running all real scenario tests...")
    print("=" * 60)
    
    test = RealScenarioTest()
    
    results = []
    
    # Run tests
    results.append(test.test_customer_support_conversation())
    results.append(test.test_technical_discussion())
    results.append(test.test_long_running_conversation(30))
    results.append(test.test_concurrent_conversations(3, 10))
    
    # Summary
    print("\\n" + "=" * 60)
    print("📊 Scenario Test Summary:")
    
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
    run_all_scenario_tests()
