"""
Lossless Context Configuration - Configuration for lossless context system.

Provides configuration options for enabling and customizing the lossless
context system behavior.
"""

import os
import yaml
from typing import Dict, Any, Optional
from dataclasses import dataclass, asdict
from pathlib import Path

@dataclass
class LosslessConfig:
    """Configuration for lossless context system."""
    
    # Enable/disable lossless context system
    enabled: bool = False
    
    # Database path
    db_path: str = "~/.hermes/context-store.db"
    
    # Large file storage path
    large_file_path: str = "~/.hermes/large-files"
    
    # Thresholds for large file externalization
    large_file_size_threshold_kb: int = 10  # 10KB
    large_file_token_threshold: int = 2000  # 2000 tokens
    
    # Summary generation settings
    auto_summarize_enabled: bool = True
    auto_summarize_message_threshold: int = 20  # Summarize every 20 messages
    summary_batch_size: int = 10  # Messages per leaf summary
    
    # Summary depth settings
    max_summary_depth: int = 3  # Maximum depth for condensed summaries
    max_leaf_summaries: int = 10  # Maximum leaf summaries before condensing
    
    # Search settings
    search_enabled: bool = True
    search_limit: int = 20
    
    # Cleanup settings
    cleanup_enabled: bool = True
    cleanup_days: int = 30  # Clean up data older than 30 days
    
    # Performance settings
    cache_enabled: bool = True
    cache_size: int = 1000  # Maximum cached items
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'LosslessConfig':
        """Create from dictionary."""
        return cls(**data)

def _get_config_path() -> Path:
    """Get configuration file path."""
    hermes_home = os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes"))
    return Path(hermes_home) / "config.yaml"

def load_lossless_config() -> LosslessConfig:
    """Load lossless configuration from config.yaml.
    
    Returns:
        LosslessConfig instance
    """
    config_path = _get_config_path()
    
    if not config_path.exists():
        return LosslessConfig()
    
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config_data = yaml.safe_load(f) or {}
        
        # Look for lossless configuration
        lossless_data = config_data.get('lossless_context', {})
        
        if not lossless_data:
            return LosslessConfig()
        
        return LosslessConfig.from_dict(lossless_data)
        
    except Exception as e:
        print(f"Warning: Failed to load lossless config: {e}")
        return LosslessConfig()

def save_lossless_config(config: LosslessConfig) -> bool:
    """Save lossless configuration to config.yaml.
    
    Args:
        config: LosslessConfig instance
        
    Returns:
        True if saved successfully
    """
    config_path = _get_config_path()
    
    try:
        # Load existing config
        if config_path.exists():
            with open(config_path, 'r', encoding='utf-8') as f:
                config_data = yaml.safe_load(f) or {}
        else:
            config_data = {}
        
        # Update lossless configuration
        config_data['lossless_context'] = config.to_dict()
        
        # Save config
        with open(config_path, 'w', encoding='utf-8') as f:
            yaml.dump(config_data, f, default_flow_style=False, allow_unicode=True)
        
        return True
        
    except Exception as e:
        print(f"Error: Failed to save lossless config: {e}")
        return False

def update_lossless_config(**kwargs) -> bool:
    """Update lossless configuration.
    
    Args:
        **kwargs: Configuration options to update
        
    Returns:
        True if updated successfully
    """
    config = load_lossless_config()
    
    for key, value in kwargs.items():
        if hasattr(config, key):
            setattr(config, key, value)
    
    return save_lossless_config(config)

def get_lossless_config() -> LosslessConfig:
    """Get lossless configuration.
    
    Returns:
        LosslessConfig instance
    """
    return load_lossless_config()

def is_lossless_enabled() -> bool:
    """Check if lossless context is enabled.
    
    Returns:
        True if enabled
    """
    config = load_lossless_config()
    return config.enabled

def enable_lossless_context_system() -> bool:
    """Enable lossless context system.
    
    Returns:
        True if enabled successfully
    """
    return update_lossless_config(enabled=True)

def disable_lossless_context_system() -> bool:
    """Disable lossless context system.
    
    Returns:
        True if disabled successfully
    """
    return update_lossless_config(enabled=False)

# CLI commands for configuration
def show_lossless_config():
    """Show current lossless configuration."""
    config = load_lossless_config()
    
    print("\n📋 Lossless Context Configuration")
    print("=" * 50)
    print(f"Enabled: {config.enabled}")
    print(f"Database: {config.db_path}")
    print(f"Large files: {config.large_file_path}")
    print(f"\nThresholds:")
    print(f"  Large file size: {config.large_file_size_threshold_kb}KB")
    print(f"  Large file tokens: {config.large_file_token_threshold}")
    print(f"\nSummary settings:")
    print(f"  Auto-summarize: {config.auto_summarize_enabled}")
    print(f"  Message threshold: {config.auto_summarize_message_threshold}")
    print(f"  Batch size: {config.summary_batch_size}")
    print(f"  Max depth: {config.max_summary_depth}")
    print(f"\nSearch settings:")
    print(f"  Enabled: {config.search_enabled}")
    print(f"  Limit: {config.search_limit}")
    print(f"\nCleanup settings:")
    print(f"  Enabled: {config.cleanup_enabled}")
    print(f"  Days: {config.cleanup_days}")

def main():
    """CLI interface for configuration."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Lossless Context Configuration")
    parser.add_argument("--show", action="store_true", help="Show current configuration")
    parser.add_argument("--enable", action="store_true", help="Enable lossless context")
    parser.add_argument("--disable", action="store_true", help="Disable lossless context")
    parser.add_argument("--set", nargs=2, metavar=("KEY", "VALUE"), help="Set configuration option")
    
    args = parser.parse_args()
    
    if args.show:
        show_lossless_config()
    elif args.enable:
        if enable_lossless_context_system():
            print("✅ Lossless context system enabled")
        else:
            print("❌ Failed to enable lossless context system")
    elif args.disable:
        if disable_lossless_context_system():
            print("✅ Lossless context system disabled")
        else:
            print("❌ Failed to disable lossless context system")
    elif args.set:
        key, value = args.set
        # Try to convert value to appropriate type
        if value.lower() in ('true', 'yes', '1'):
            value = True
        elif value.lower() in ('false', 'no', '0'):
            value = False
        elif value.isdigit():
            value = int(value)
        
        if update_lossless_config(**{key: value}):
            print(f"✅ Set {key} = {value}")
        else:
            print(f"❌ Failed to set {key}")
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
