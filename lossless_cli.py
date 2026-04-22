"""
Lossless Context CLI - Command-line interface for lossless context management.

Usage:
    python lossless_cli.py <command> [options]

Commands:
    stats       Show context statistics
    search      Search across all context types
    describe    Describe a summary
    expand      Expand a summary to its sources
    cleanup     Clean up old data
    test        Run integration tests
"""

import argparse
import asyncio
import json
import sys
from typing import List, Dict, Any

from agent.lossless_system import get_lossless_system
from agent.context_store import ContextStore

def format_output(data: Dict[str, Any], indent: int = 2) -> str:
    """Format output for display."""
    return json.dumps(data, indent=indent, ensure_ascii=False, default=str)

def cmd_stats(args):
    """Show context statistics."""
    system = get_lossless_system()
    
    if args.session:
        state = system.get_state(args.session)
        print(f"\n📊 Context State for Session: {args.session}")
        print("=" * 60)
        print(f"Conversation ID: {state.conversation_id}")
        print(f"Messages: {state.message_count}")
        print(f"Total Tokens: {state.total_tokens}")
        print(f"\nSummary Statistics:")
        print(format_output(state.summary_stats))
        print(f"\nLarge File Statistics:")
        print(format_output(state.large_file_stats))
    else:
        # Global stats
        store = ContextStore()
        conn = store._get_conn()
        
        conv_count = conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
        msg_count = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        summary_count = conn.execute("SELECT COUNT(*) FROM summaries").fetchone()[0]
        
        large_file_stats = system.large_file_manager.get_stats()
        
        print("\n📊 Global Context Statistics")
        print("=" * 60)
        print(f"Conversations: {conv_count}")
        print(f"Messages: {msg_count}")
        print(f"Summaries: {summary_count}")
        print(f"\nLarge Files:")
        print(format_output(large_file_stats))

def cmd_search(args):
    """Search across all context types."""
    system = get_lossless_system()
    
    if not args.session:
        print("❌ Error: --session required for search")
        return
    
    results = system.search(
        session_id=args.session,
        query=args.query,
        search_messages=args.messages,
        search_summaries=args.summaries,
        search_files=args.files,
        limit=args.limit
    )
    
    print(f"\n🔍 Search Results for: {args.query}")
    print("=" * 60)
    
    if results['messages']:
        print(f"\n📝 Messages ({len(results['messages'])} found):")
        for msg in results['messages'][:5]:
            print(f"  [{msg['role']}] {msg['content']}")
    
    if results['summaries']:
        print(f"\n📋 Summaries ({len(results['summaries'])} found):")
        for summary in results['summaries'][:5]:
            print(f"  [Depth {summary['depth']}] {summary['content_preview']}")
    
    if results['files']:
        print(f"\n📁 Large Files ({len(results['files'])} found):")
        for file in results['files'][:5]:
            print(f"  {file['original_name']} ({file['size_mb']}MB): {file['summary']}")

def cmd_describe(args):
    """Describe a summary."""
    system = get_lossless_system()
    
    result = system.describe_summary(args.summary_id)
    
    if result:
        print(f"\n📄 Summary Description: {args.summary_id}")
        print("=" * 60)
        print(f"Depth: {result['depth']}")
        print(f"Kind: {result['kind']}")
        print(f"Token Count: {result['token_count']}")
        print(f"Source Count: {result['source_count']}")
        print(f"Time Range: {result['time_range'][0]} to {result['time_range'][1]}")
        print(f"\nContent:\n{result['content']}")
        print(f"\nSources: {len(result['sources'])}")
        for source in result['sources'][:10]:
            print(f"  - {source[0]}: {source[1]}")
    else:
        print(f"❌ Summary not found: {args.summary_id}")

def cmd_expand(args):
    """Expand a summary to its sources."""
    system = get_lossless_system()
    
    result = system.expand_summary(
        args.summary_id,
        max_depth=args.depth,
        include_content=args.content
    )
    
    if result:
        print(f"\n🔍 Expanded Summary: {args.summary_id}")
        print("=" * 60)
        print(f"Total Messages: {result['total_messages']}")
        print(f"Depth Traversed: {result['depth_traversed']}")
        
        for item in result['expanded_items']:
            print(f"\n[{item['kind'].upper()}] {item['summary_id']}")
            print(f"  Depth: {item['depth']}")
            print(f"  Tokens: {item['token_count']}")
            print(f"  Sources: {len(item['sources'])}")
            
            if args.content and 'content' in item:
                content_preview = item['content'][:200] + "..." if len(item['content']) > 200 else item['content']
                print(f"  Content: {content_preview}")
    else:
        print(f"❌ Failed to expand summary: {args.summary_id}")

def cmd_cleanup(args):
    """Clean up old data."""
    system = get_lossless_system()
    
    print(f"\n🗑️  Cleaning up data older than {args.days} days...")
    result = system.cleanup(days=args.days)
    
    print(f"Deleted {result['conversations_deleted']} conversations")
    print(f"Deleted {result['files_deleted']} large files")

def cmd_test(args):
    """Run integration tests."""
    print("\n🧪 Running Lossless Context Integration Tests")
    print("=" * 60)
    
    system = get_lossless_system()
    test_session = "test_session_001"
    
    try:
        # Test 1: Add messages
        print("\n1️⃣  Testing message addition...")
        for i in range(5):
            result = system.add_message(
                session_id=test_session,
                role="user" if i % 2 == 0 else "assistant",
                content=f"Test message {i+1}: This is a test message for the lossless context system.",
                token_count=20
            )
            print(f"  Added message {i+1}: {result['message_id']}")
        
        # Test 2: Get context
        print("\n2️⃣  Testing context retrieval...")
        context = system.get_context(test_session, max_tokens=1000)
        print(f"  Retrieved {len(context['items'])} context items")
        print(f"  Total tokens: {context['total_tokens']}")
        
        # Test 3: Search
        print("\n3️⃣  Testing search...")
        search_results = system.search(test_session, query="test", limit=10)
        print(f"  Found {len(search_results['messages'])} messages")
        
        # Test 4: Get state
        print("\n4️⃣  Testing state retrieval...")
        state = system.get_state(test_session)
        print(f"  Messages: {state.message_count}")
        print(f"  Tokens: {state.total_tokens}")
        
        print("\n✅ All tests passed!")
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()

def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Lossless Context Management CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Command to execute')
    
    # Stats command
    stats_parser = subparsers.add_parser('stats', help='Show context statistics')
    stats_parser.add_argument('--session', help='Session ID (optional)')
    
    # Search command
    search_parser = subparsers.add_parser('search', help='Search across all context types')
    search_parser.add_argument('query', help='Search query')
    search_parser.add_argument('--session', required=True, help='Session ID')
    search_parser.add_argument('--messages', action='store_true', default=True, help='Search messages')
    search_parser.add_argument('--summaries', action='store_true', default=True, help='Search summaries')
    search_parser.add_argument('--files', action='store_true', default=True, help='Search large files')
    search_parser.add_argument('--limit', type=int, default=20, help='Maximum results')
    
    # Describe command
    describe_parser = subparsers.add_parser('describe', help='Describe a summary')
    describe_parser.add_argument('summary_id', help='Summary ID')
    
    # Expand command
    expand_parser = subparsers.add_parser('expand', help='Expand a summary to its sources')
    expand_parser.add_argument('summary_id', help='Summary ID')
    expand_parser.add_argument('--depth', type=int, default=10, help='Maximum depth to traverse')
    expand_parser.add_argument('--content', action='store_true', default=True, help='Include content')
    
    # Cleanup command
    cleanup_parser = subparsers.add_parser('cleanup', help='Clean up old data')
    cleanup_parser.add_argument('--days', type=int, default=30, help='Days threshold')
    
    # Test command
    test_parser = subparsers.add_parser('test', help='Run integration tests')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Run command
    ({
        'stats': cmd_stats,
        'search': cmd_search,
        'describe': cmd_describe,
        'expand': cmd_expand,
        'cleanup': cmd_cleanup,
        'test': cmd_test
    }[args.command](args))

if __name__ == "__main__":
    main()
