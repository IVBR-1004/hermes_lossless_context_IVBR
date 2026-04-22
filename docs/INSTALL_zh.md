# 📦 安装教程 — Hermes 无损上下文系统

**即插即用模块，适用于任何 Hermes Agent 安装。无需 Fork 整个项目。**

---

## 环境要求

- Python 3.10+
- 已安装 [Hermes Agent](https://github.com/NousResearch/hermes-agent)
- SQLite 3.35+（Python 自带）

---

## 快速安装（2 分钟）

### 第一步：下载模块

```bash
git clone https://github.com/IVBR-1004/hermes_lossless_context_IVBR.git
cd hermes_lossless_context_IVBR
```

### 第二步：复制到你的 Hermes 目录

```bash
# 把整个 lossless 目录复制到你的 hermes-agent/agent/ 下
cp -r agent/ /你的路径/hermes-agent/agent/lossless/

# 或者如果你的 agent 目录在 ~/.hermes/hermes-agent/agent/
cp -r agent/ ~/.hermes/hermes-agent/agent/lossless/
```

### 第三步：在代码中启用

在 Agent 初始化后加这 2 行：

```python
from agent.lossless.lossless_auto_integration import enable_lossless_context
enable_lossless_context(agent)
```

### 第四步：验证安装

```bash
cd /你的路径/hermes-agent
python -c "from agent.lossless.lossless_system import LosslessContextSystem; print('✅ 无损系统加载成功')"
```

---

## 配置

编辑 `~/.hermes/config.yaml`：

```yaml
# 无损上下文系统配置
lossless:
  enabled: true
  max_context_tokens: 50000      # 上下文窗口最大 token 数
  compression_threshold: 0.8     # 使用 80% 时触发压缩
  dag_depth: 5                   # 话题 DAG 追踪轮数
  cache_size: 1000               # LRU 缓存条目数
  fts5_search: true              # 启用全文搜索
  multi_session_isolation: true  # 每个会话独立记忆
```

---

## 高级：手动集成

如果你需要比 `enable_lossless_context()` 更细的控制：

```python
from agent.lossless.lossless_system import LosslessContextSystem
from agent.lossless.lossless_monitor import get_lossless_monitor
from agent.lossless.lossless_cache import LosslessCache

# 初始化核心系统
system = LosslessContextSystem(
    db_path="~/.hermes/context-store.db",
    max_tokens=50000,
    dag_depth=5
)

# 初始化监控器
monitor = get_lossless_monitor()
monitor.enable("你的会话ID")

# 使用系统
system.store_message("user", "你好，我们聊聊 Python")
system.store_message("assistant", "当然！你想了解什么？")

# 搜索上下文
results = system.search("Python", limit=5)

# 获取压缩后的上下文给 LLM
context = system.get_context(max_tokens=10000)
```

---

## 与现有 Hermes 功能集成

### 配合 Cron 定时任务

```python
# 在你的 cron 脚本中
from agent.lossless.lossless_system import LosslessContextSystem

system = LosslessContextSystem()
# 定时任务可以访问共享的上下文存储
recent = system.get_recent_context(hours=24)
```

### 配合 Gateway（Telegram/Discord 等）

无损系统自动兼容 Gateway，无需额外配置。每个平台会话有独立的记忆空间。

### 配合 Skills 技能系统

技能可以查询无损系统获取上下文：

```python
# 在你的 SKILL.md 或技能脚本中
from agent.lossless.session_search import search_context

# 查找相关的历史对话
results = search_context("部署问题", limit=3)
```

---

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| `ModuleNotFoundError: agent.lossless` | 确保文件夹在 `agent/lossless/` 而不是 `agent/lossless/agent/` |
| 上下文不持久化 | 检查 `~/.hermes/context-store.db` 的文件权限 |
| 内存占用过高 | 在配置中减小 `cache_size` |
| 压缩太激进 | 调低 `compression_threshold`（如改为 0.9） |
| 搜索无结果 | 重建 FTS5 索引：`python -m agent.lossless.lossless_cli --rebuild-index` |

---

## 卸载

```bash
rm -rf /路径/hermes-agent/agent/lossless/
# 在 config.yaml 中关闭：
# lossless:
#   enabled: false
```

---

**需要帮助？** 提交 [GitHub Issue](https://github.com/IVBR-1004/hermes_lossless_context_IVBR/issues)
