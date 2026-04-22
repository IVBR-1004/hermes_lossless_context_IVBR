# 📦 Installation Guide — Hermes Lossless Context System

**Drop-in module for any Hermes Agent installation. No fork required.**

---

## Prerequisites

- Python 3.10+
- An existing [Hermes Agent](https://github.com/NousResearch/hermes-agent) installation
- SQLite 3.35+ (included with Python)

---

## Quick Install (2 minutes)

### Step 1: Download the Module

```bash
git clone https://github.com/IVBR-1004/hermes_lossless_context_IVBR.git
cd hermes_lossless_context_IVBR
```

### Step 2: Copy to Your Hermes Installation

```bash
# Copy the entire lossless directory into your hermes-agent/agent/
cp -r agent/ /path/to/your/hermes-agent/agent/lossless/

# Or if your agent directory is at ~/.hermes/hermes-agent/agent/
cp -r agent/ ~/.hermes/hermes-agent/agent/lossless/
```

### Step 3: Enable in Your Code

Add these 2 lines after your agent initializes:

```python
from agent.lossless.lossless_auto_integration import enable_lossless_context
enable_lossless_context(agent)
```

### Step 4: Verify

```bash
cd /path/to/your/hermes-agent
python -c "from agent.lossless.lossless_system import LosslessContextSystem; print('✅ Lossless system loaded successfully')"
```

---

## Configuration

Create or edit `~/.hermes/config.yaml`:

```yaml
# Lossless Context System Configuration
lossless:
  enabled: true
  max_context_tokens: 50000      # Max tokens in context window
  compression_threshold: 0.8     # Compress when 80% full
  dag_depth: 5                   # How many turns to track for topic DAG
  cache_size: 1000               # LRU cache entries
  fts5_search: true              # Enable full-text search
  multi_session_isolation: true  # Separate memory per session
```

---

## Advanced: Manual Integration

If you need more control than `enable_lossless_context()`:

```python
from agent.lossless.lossless_system import LosslessContextSystem
from agent.lossless.lossless_monitor import get_lossless_monitor
from agent.lossless.lossless_cache import LosslessCache

# Initialize core system
system = LosslessContextSystem(
    db_path="~/.hermes/context-store.db",
    max_tokens=50000,
    dag_depth=5
)

# Initialize monitor
monitor = get_lossless_monitor()
monitor.enable("your-session-id")

# Use the system
system.store_message("user", "Hello, let's talk about Python")
system.store_message("assistant", "Sure! What would you like to know?")

# Search context
results = system.search("Python", limit=5)

# Get compressed context for LLM
context = system.get_context(max_tokens=10000)
```

---

## Integration with Existing Hermes Features

### With Cron Jobs

```python
# In your cron job script
from agent.lossless.lossless_system import LosslessContextSystem

system = LosslessContextSystem()
# Cron jobs can access shared context store
recent = system.get_recent_context(hours=24)
```

### With Gateway (Telegram/Discord/etc)

The lossless system automatically works with the gateway — no extra config needed. Each platform session gets its own isolated memory space.

### With Skills

Skills can query the lossless system for context:

```python
# In your SKILL.md or skill script
from agent.lossless.session_search import search_context

# Find relevant previous conversations
results = search_context("deployment issues", limit=3)
```

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `ModuleNotFoundError: agent.lossless` | Make sure the folder is at `agent/lossless/` not `agent/lossless/agent/` |
| Context not persisting | Check `~/.hermes/context-store.db` permissions |
| High memory usage | Reduce `cache_size` in config |
| Compression too aggressive | Lower `compression_threshold` (e.g. 0.9) |
| Search returns nothing | Rebuild FTS5 index: `python -m agent.lossless.lossless_cli --rebuild-index` |

---

## Uninstall

```bash
rm -rf /path/to/hermes-agent/agent/lossless/
# Remove from config.yaml:
# lossless:
#   enabled: false
```

---

**Need help?** Open an issue at [GitHub Issues](https://github.com/IVBR-1004/hermes_lossless_context_IVBR/issues)
