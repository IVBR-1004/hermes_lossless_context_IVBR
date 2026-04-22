# Lossless Context System - Complete Documentation

## 📋 Overview

The Lossless Context System is a comprehensive solution for managing conversation context in Hermes Agent. It provides intelligent summarization, search, and retrieval capabilities while maintaining full conversation history.

## 🎯 Key Features

### 1. **DAG Summary System**
- Multi-level summarization (Leaf → Condensed → Abstract)
- Automatic summarization triggered every 20 messages
- Different prompts per depth level for increasing abstraction
- Source tracking for full traceability

### 2. **Deep Context Retrieval**
- Full-text search across messages, summaries, and files
- Context reconstruction from any point in conversation
- Timeline-based retrieval
- Topic-based search

### 3. **Large File Handling**
- Automatic externalization of large content (>10KB or >2000 tokens)
- Disk storage with metadata tracking
- Automatic summary generation for large files
- Content deduplication

### 4. **Performance Optimization**
- LRU caching for context, search, and summaries
- Configurable cache sizes and TTL
- Batch processing for message storage
- Auto-flush mechanism

### 5. **Error Handling**
- Comprehensive error handling with retry mechanisms
- Error statistics and logging
- Graceful degradation on failures
- Configurable retry policies

### 6. **Configuration System**
- YAML-based configuration
- Enable/disable functionality
- Configurable thresholds and parameters
- CLI management tools

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Lossless Context System                   │
├─────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │  Monitor     │  │    Hooks     │  │  Integration │      │
│  │  (Input)     │──│  (Processing)│──│  (Output)    │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│         │                  │                  │              │
│         ▼                  ▼                  ▼              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │              Lossless System Core                     │  │
│  │  ┌────────────┐  ┌────────────┐  ┌────────────┐     │  │
│  │  │ DAG Summary│  │   Search   │  │ Large File │     │  │
│  │  │  Manager   │  │   Engine   │  │  Manager   │     │  │
│  │  └────────────┘  └────────────┘  └────────────┘     │  │
│  │         │                │                │          │  │
│  │         ▼                ▼                ▼          │  │
│  │  ┌──────────────────────────────────────────────┐   │  │
│  │  │           Context Store (SQLite)             │   │  │
│  │  │  ┌─────────┐  ┌─────────┐  ┌─────────┐     │   │  │
│  │  │  │Messages │  │Summaries│  │  Files  │     │   │  │
│  │  │  └─────────┘  └─────────┘  └─────────┘     │   │  │
│  │  └──────────────────────────────────────────────┘   │  │
│  └──────────────────────────────────────────────────────┘  │
│         │                  │                  │              │
│         ▼                  ▼                  ▼              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │    Cache     │  │    Error     │  │   Config     │      │
│  │   Manager    │  │   Handler    │  │   Manager    │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### 1. **Enable Lossless Context**

```bash
# Enable via CLI
python3 agent/lossless_config.py --enable

# Or programmatically
from agent.lossless_config import enable_lossless_context_system
enable_lossless_context_system()
```

### 2. **Use in Your Code**

```python
from agent.lossless_monitor import get_lossless_monitor

# Get monitor instance
monitor = get_lossless_monitor()

# Enable for session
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
```

### 3. **Use Hooks Directly**

```python
from agent.lossless_hooks import get_lossless_hooks

hooks = get_lossless_hooks()
hooks.enable(session_id="my_session")

# Store messages
hooks.on_message_sent(role="user", content="Hello", token_count=10)

# Get context
context = hooks.on_context_needed(max_tokens=50000)

# Search
results = hooks.on_search_needed(query="query", limit=10)

# Get stats
stats = hooks.get_stats()
```

## 📊 Configuration

### Configuration File (`config.yaml`)

```yaml
lossless_context:
  enabled: true
  db_path: "~/.hermes/context-store.db"
  large_file_path: "~/.hermes/large-files"
  
  # Thresholds
  large_file_size_threshold_kb: 10
  large_file_token_threshold: 2000
  
  # Summary settings
  auto_summarize_enabled: true
  auto_summarize_message_threshold: 20
  summary_batch_size: 10
  max_summary_depth: 3
  
  # Search settings
  search_enabled: true
  search_limit: 20
  
  # Cleanup settings
  cleanup_enabled: true
  cleanup_days: 30
  
  # Performance settings
  cache_enabled: true
  cache_size: 1000
```

### CLI Commands

```bash
# Show current configuration
python3 agent/lossless_config.py --show

# Enable lossless context
python3 agent/lossless_config.py --enable

# Disable lossless context
python3 agent/lossless_config.py --disable

# Set configuration option
python3 agent/lossless_config.py --set enabled true
python3 agent/lossless_config.py --set auto_summarize_message_threshold 30
```

## 🔧 API Reference

### LosslessContextMonitor

#### Methods

- `enable(session_id: str) -> bool` - Enable monitoring
- `disable()` - Disable monitoring
- `pause()` - Pause monitoring
- `resume()` - Resume monitoring
- `on_user_message(content: str, metadata: Dict = None) -> bool` - Handle user message
- `on_assistant_message(content: str, metadata: Dict = None) -> bool` - Handle assistant message
- `on_tool_message(tool_name: str, content: str, metadata: Dict = None) -> bool` - Handle tool message
- `flush()` - Manually flush message queue
- `get_context(max_tokens: int = 50000) -> Dict` - Get context for next turn
- `search(query: str, limit: int = 10) -> Dict` - Search for information
- `get_stats() -> Dict` - Get statistics
- `get_monitor_stats() -> Dict` - Get monitor statistics

### LosslessContextHooks

#### Methods

- `enable(session_id: str) -> bool` - Enable hooks
- `disable()` - Disable hooks
- `is_enabled() -> bool` - Check if enabled
- `on_message_sent(role: str, content: str, token_count: int = 0, tool_call_id: str = None) -> Dict` - Store message
- `on_context_needed(max_tokens: int = 50000, include_summaries: bool = True, include_messages: bool = True) -> Dict` - Get context
- `on_search_needed(query: str, search_messages: bool = True, search_summaries: bool = True, search_files: bool = True, limit: int = 20) -> Dict` - Search
- `describe_summary(summary_id: str) -> Dict` - Describe summary
- `expand_summary(summary_id: str, max_depth: int = 10, include_content: bool = True) -> Dict` - Expand summary
- `get_stats() -> Dict` - Get statistics

### DAGSummaryManager

#### Methods

- `create_leaf_summary(conversation_id: int, message_ids: List[int], session_id: str = None) -> str` - Create leaf summary
- `create_condensed_summary(conversation_id: int, source_summary_ids: List[str], target_depth: SummaryDepth) -> str` - Create condensed summary
- `auto_summarize_conversation(conversation_id: int, session_id: str, batch_size: int = 10) -> Dict` - Auto-summarize conversation
- `get_summary_stats(conversation_id: int) -> Dict` - Get summary statistics

### DAGTraversal

#### Methods

- `describe_summary(summary_id: str) -> DescribeResult` - Describe summary
- `expand_summary(summary_id: str, max_depth: int = 10, include_content: bool = True) -> ExpandResult` - Expand summary
- `get_messages_from_summary(summary_id: str, include_content: bool = True) -> List[Dict]` - Get messages from summary
- `search_summaries(conversation_id: int, query: str, max_results: int = 10) -> List[Dict]` - Search summaries
- `reconstruct_context(conversation_id: int, summary_id: str, max_tokens: int = 50000) -> Dict` - Reconstruct context

### LargeFileManager

#### Methods

- `should_externalize(content: str, token_count: int = None) -> bool` - Check if content should be externalized
- `externalize(content: str, session_id: str, conversation_id: int, original_name: str = None, mime_type: str = "text/plain") -> LargeFileMetadata` - Externalize content
- `get_file(file_id: str) -> LargeFileMetadata` - Get file metadata
- `read_content(file_id: str) -> str` - Read file content
- `list_files(conversation_id: int = None, session_id: str = None, limit: int = 100) -> List[LargeFileMetadata]` - List files
- `search_files(query: str, conversation_id: int = None, limit: int = 20) -> List[LargeFileMetadata]` - Search files
- `delete_file(file_id: str) -> bool` - Delete file
- `cleanup_old_files(days: int = 30) -> int` - Cleanup old files
- `get_stats() -> Dict` - Get statistics

## 📈 Performance

### Performance Characteristics

| Operation | Performance | Notes |
|-----------|-------------|-------|
| Message Storage | ~1 message/second | Includes LLM summary generation |
| Search | ~1.5ms | FTS5 search |
| Context Retrieval | ~0.2ms | Cached results |
| Summary Generation | ~5-10 seconds | Depends on LLM response time |

### Optimization Tips

1. **Disable Auto-Summarization** for high-throughput scenarios
2. **Increase Cache Size** for better performance
3. **Use Batch Processing** for message storage
4. **Enable Cleanup** to manage storage size

## 🔍 Troubleshooting

### Common Issues

1. **Slow Message Storage**
   - Disable auto-summarization: `auto_summarize_enabled: false`
   - Increase batch size: `summary_batch_size: 20`

2. **Search Returns No Results**
   - Check if FTS5 index is built
   - Verify conversation_id is correct
   - Check search query syntax

3. **Summary Generation Fails**
   - Check LLM provider configuration
   - Verify API key is valid
   - Check network connectivity

4. **Database Errors**
   - Check database path permissions
   - Verify SQLite version supports FTS5
   - Check disk space

### Debug Commands

```bash
# Check database status
python3 -c "from agent.lossless_system import get_lossless_system; system = get_lossless_system(); print(system.get_state('session_id'))"

# Check cache statistics
python3 -c "from agent.lossless_cache import get_all_cache_stats; print(get_all_cache_stats())"

# Check error statistics
python3 -c "from agent.lossless_error_handling import get_error_handler; print(get_error_handler().get_error_stats())"

# Run performance tests
python3 agent/lossless_performance_test.py
```

## 🎯 Use Cases

### 1. **Long-running Conversations**
- Maintain context across many messages
- Automatic summarization to reduce token usage
- Search for information from earlier in conversation

### 2. **Knowledge Base**
- Store and retrieve information from conversations
- Search across all stored conversations
- Build searchable knowledge base

### 3. **Context Recovery**
- Recover context after session reset
- Retrieve information from previous sessions
- Continue conversations from where they left off

### 4. **Analysis and Reporting**
- Analyze conversation patterns
- Generate reports on conversation topics
- Track user preferences and history

## 🔮 Future Enhancements

### Planned Features

1. **Vector Search** - Semantic search using embeddings
2. **Multi-modal Support** - Images, audio, video processing
3. **Distributed Storage** - Support for multiple databases
4. **Real-time Sync** - Synchronization across multiple instances
5. **Advanced Analytics** - Conversation insights and trends

### Contributing

To contribute to the Lossless Context System:

1. Fork the repository
2. Create a feature branch
3. Implement your changes
4. Add tests
5. Submit a pull request

## 📚 Additional Resources

- **Source Code**: `agent/lossless_*.py`
- **Tests**: `agent/lossless_performance_test.py`
- **Configuration**: `agent/lossless_config.py`
- **Examples**: `agent/lossless_example.py`

---

**Version**: 1.0.0
**Last Updated**: 2026-04-22
**Status**: Production Ready
