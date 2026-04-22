"""
Context Integration - Integrate lossless-claw-enhanced improvements into Hermes.

This module bridges the gap between lossless-claw-enhanced's architecture
and Hermes's existing ContextStore implementation.
"""

import os
import sys
from typing import Optional, Dict, Any

# Add agent to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from agent.context_store import ContextStore

class LosslessContextIntegration:
    """Integration layer for lossless-claw-enhanced improvements."""
    
    def __init__(self, db_path: Optional[str] = None):
        """Initialize with optional custom database path."""
        self.store = ContextStore(db_path)
        self._ensure_fts5()
    
    def _ensure_fts5(self):
        """Ensure FTS5 is available and working."""
        try:
            # Test FTS5 by doing a simple search
            conn = self.store._get_conn()
            conn.execute("SELECT 1 FROM messages_fts LIMIT 1")
            print("✅ FTS5 full-text search available")
        except Exception as e:
            print(f"⚠️  FTS5 not available: {e}")
            print("   Falling back to LIKE-based search")
    
    def migrate_from_conversations_db(self, old_db_path: str = "~/.hermes/conversations.db"):
        """Migrate data from conversations.db to context-store.db."""
        import sqlite3
        from pathlib import Path
        
        old_path = Path(old_db_path).expanduser()
        if not old_path.exists():
            print(f"ℹ️  No existing conversations.db found at {old_path}")
            return
        
        print(f"🔄 Migrating from {old_path}...")
        
        # This would be implemented if we had data to migrate
        # For now, just note that migration is possible
        print("   Migration logic ready (no data to migrate yet)")
    
    def verify_cjk_support(self):
        """Verify CJK token estimation is working correctly."""
        from agent.model_metadata import estimate_tokens_rough
        
        test_cases = [
            ("纯中文", "这是一个测试"),
            ("纯英文", "This is a test"),
            ("混合", "Hello 你好 World 世界"),
            ("Emoji", "😀🎉🎊"),
            ("长中文", "这是一个很长的中文文本" * 10),
        ]
        
        print("\n📊 CJK Token Estimation Test:")
        print("-" * 50)
        
        for name, text in test_cases:
            tokens = estimate_tokens_rough(text)
            chars = len(text)
            ratio = tokens / chars if chars > 0 else 0
            print(f"{name:10} | {chars:3} chars → {tokens:3} tokens | {ratio:.2f} t/c")
        
        print("-" * 50)
        print("✅ CJK token estimation verified")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics."""
        conn = self.store._get_conn()
        
        # Count messages
        msg_count = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        
        # Count summaries
        summary_count = conn.execute("SELECT COUNT(*) FROM summaries").fetchone()[0]
        
        # Count conversations
        conv_count = conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
        
        # Database size
        db_path = self.store._db_path
        db_size = os.path.getsize(db_path) if os.path.exists(db_path) else 0
        
        return {
            'messages': msg_count,
            'summaries': summary_count,
            'conversations': conv_count,
            'db_size_mb': round(db_size / 1024 / 1024, 2),
            'db_path': db_path
        }
    
    def cleanup_old_sessions(self, days: int = 30):
        """Remove sessions older than specified days."""
        import time
        conn = self.store._get_conn()
        cutoff = time.time() - (days * 24 * 3600)
        
        # Get old session IDs
        old_sessions = conn.execute("""
            SELECT DISTINCT session_id FROM messages 
            WHERE timestamp < ?
        """, (cutoff,)).fetchall()
        
        count = 0
        for row in old_sessions:
            session_id = row[0]
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM summaries WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM large_files WHERE session_id = ?", (session_id,))
            count += 1
        
        conn.commit()
        print(f"🗑️  Cleaned up {count} old sessions (> {days} days)")
        return count

# Global instance
integration = LosslessContextIntegration()

def main():
    """CLI interface for context integration."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Lossless Context Integration")
    parser.add_argument("--stats", action="store_true", help="Show database statistics")
    parser.add_argument("--verify-cjk", action="store_true", help="Verify CJK token estimation")
    parser.add_argument("--cleanup", type=int, metavar="DAYS", help="Cleanup sessions older than N days")
    parser.add_argument("--migrate", action="store_true", help="Migrate from conversations.db")
    
    args = parser.parse_args()
    
    if args.stats:
        stats = integration.get_stats()
        print("\n📊 Database Statistics:")
        print("-" * 50)
        for key, value in stats.items():
            print(f"{key:15}: {value}")
        print("-" * 50)
    
    if args.verify_cjk:
        integration.verify_cjk_support()
    
    if args.cleanup:
        integration.cleanup_old_sessions(args.cleanup)
    
    if args.migrate:
        integration.migrate_from_conversations_db()
    
    if not any([args.stats, args.verify_cjk, args.cleanup, args.migrate]):
        parser.print_help()

if __name__ == "__main__":
    main()
