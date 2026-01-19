# Package Internals - Engineering Notes

## Core Files

### agent.py - Main Orchestrator

**ClaudeCodeAgent** (line 55) is the heart of the system.

**Message Processing Loop** (process_message, line 191):
```
1. Build system prompt with current state
2. Add conversation history (excluding old system messages)
3. Add user message
4. Loop (max 50 turns):
   a. Get available tools (filtered by plan mode)
   b. Call LLM with bind_tools()
   c. If tool_calls: execute and add ToolMessages
   d. Else: extract final response and break
5. Update self.messages (history without system message)
6. Return response
```

**Key Methods:**
- `_init_tools()` (line 85): Creates and links all tools - **order matters**
- `_build_system_prompt()` (line 141): Dynamic prompt assembly
- `_get_available_tools()` (line 176): Filters by plan mode
- `_execute_tool_calls()` (line 249): Runs tools, enforces plan mode restrictions
- `on_tool_call` (line 86): Optional callback for TUI visibility

**Factory Function** (line 318):
```python
create_claude_code_agent(api_key, working_directory, sandbox_enabled)
```

### state.py - State Management

**TodoItem** fields:
- `content`: str - imperative form ("Run tests")
- `activeForm`: str - present continuous ("Running tests")
- `status`: TodoStatus enum (pending, in_progress, completed)

**TodoList** invariant: Only ONE item should be `in_progress` at a time.

**PlanMode** fields:
- `active`: bool
- `plan_file_path`: Optional[str] - the ONE file writable in plan mode

**AgentState** contains:
- `todos`: TodoList
- `plan_mode`: PlanMode
- `working_directory`: str
- `background_tasks`: dict - for async Bash tasks

### config.py - Configuration

**ModelTier** enum maps to model IDs:
```python
MODEL_IDS = {
    ModelTier.OPUS: "claude-opus-4-5-20251101",
    ModelTier.SONNET: "claude-sonnet-4-20250514",
    ModelTier.HAIKU: "claude-haiku-3-20240307",
}
```

**Pre-built configs:**
- `DEVELOPMENT_CONFIG`: Full access, sandbox enabled
- `REVIEW_ONLY_CONFIG`: Read-only operations
- `EXPLORATION_CONFIG`: Analysis-focused

### prompts.py - System Prompts

Key prompt sections:
- `MAIN_SYSTEM_PROMPT`: Core instructions, tool usage policy, safety rules
- `PLAN_MODE_PROMPT`: Template with `{plan_file_path}` placeholder
- `TODO_GUIDANCE`: When/how to use todo tracking
- `SUBAGENT_PROMPTS`: Dict mapping agent types to specialized prompts
- `GIT_COMMIT_INSTRUCTIONS`: Safe git workflow
- `PR_CREATION_INSTRUCTIONS`: PR creation with gh CLI

### tui.py - Terminal Interface

**TUI** class provides:
- Rich markdown rendering for responses
- Spinner during LLM processing
- Command history (persisted to ~/.claude_code_replica_history)
- Commands: /quit, /reset, /todos, /verbose, /help
- Tool visibility via `agent.on_tool_call` callback

**Entry points:**
```bash
python -m claude_code_replica.tui
claude-code-replica  # after pip install
```

## Data Flow Diagram

```
User Input
    │
    ▼
┌─────────────────────────────────────────┐
│           ClaudeCodeAgent               │
│  ┌─────────────────────────────────┐   │
│  │      _build_system_prompt()      │   │
│  │  base + plan_mode + todos + env  │   │
│  └─────────────────────────────────┘   │
│                  │                      │
│                  ▼                      │
│  ┌─────────────────────────────────┐   │
│  │      LLM.bind_tools().invoke()   │   │
│  └─────────────────────────────────┘   │
│                  │                      │
│         ┌───────┴───────┐              │
│         ▼               ▼              │
│    tool_calls?     no tools            │
│         │               │              │
│         ▼               ▼              │
│  _execute_tool_calls()  return response│
│         │                              │
│         ▼                              │
│  ToolMessage results                   │
│         │                              │
│         └──────► loop ◄────────────────┘
└─────────────────────────────────────────┘
```

## Import Map

```python
# Public API (from __init__.py)
from claude_code_replica import (
    ClaudeCodeAgent,
    create_claude_code_agent,
    AgentState,
    AgentConfig,
)

# Internal imports
from .state import AgentState, TodoList, PlanMode
from .config import AgentRuntimeConfig, ModelTier
from .prompts import MAIN_SYSTEM_PROMPT
from .tools.file_tools import ReadTool, WriteTool, EditTool, GlobTool, GrepTool
from .tools.bash_tool import BashTool, TaskOutputTool, KillShellTool
from .tools.planning_tools import TodoWriteTool, EnterPlanModeTool, ExitPlanModeTool
from .tools.web_tools import WebFetchTool, WebSearchTool
from .subagents.base import TaskTool
```

## Working in This Package

### Entry Points for Common Tasks

| Task Type | Start Here | Then Read |
|-----------|------------|-----------|
| Fix agent behavior | agent.py:191 (process_message) | state.py if state-related |
| Add/modify a tool | tools/*.py (relevant file) | agent.py:85 (_init_tools) |
| Change prompts | prompts.py | agent.py:141 (_build_system_prompt) |
| Modify todo/plan mode | state.py | planning_tools.py |
| Add subagent type | subagents/base.py | prompts.py (SUBAGENT_PROMPTS) |
| Debug tool filtering | agent.py:176 (_get_available_tools) | - |

### File Reading Order

**For understanding the full flow:**
1. `state.py` - Data structures first (small, foundational)
2. `config.py` - Runtime configuration options
3. `agent.py` - Main orchestrator (reference state/config knowledge)
4. `prompts.py` - System prompt construction

**For modifying tools:**
1. `tools/CLAUDE.md` - Tool index and patterns
2. Specific tool file (file_tools.py, bash_tool.py, etc.)
3. `agent.py:85-139` - Wiring and dependencies

### Modification Checklist

**Before modifying:**
- [ ] Read the file you're changing (required for Edit tool)
- [ ] Check CLAUDE.md in that directory for pitfalls
- [ ] Identify cross-file dependencies (especially for tools)

**After modifying:**
- [ ] If tool changed: verify wiring in agent.py still works
- [ ] If state changed: check TodoWriteTool, plan mode tools
- [ ] Run `pytest` to catch regressions
