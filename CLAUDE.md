# CLAUDE.md - Engineering Notes

> **For Claude instances working on this codebase.** This file caches architecture knowledge to avoid expensive repeated exploration.

## Quick Reference

```
claude_code_replica/
├── agent.py          # Main orchestrator - ClaudeCodeAgent
├── state.py          # AgentState, TodoList, PlanMode
├── config.py         # ModelTier, SecurityConfig, runtime configs
├── prompts.py        # System prompts, guidance text
├── tui.py            # Terminal UI for testing
├── tools/
│   ├── file_tools.py # Read, Write, Edit, Glob, Grep
│   ├── bash_tool.py  # Bash, TaskOutput, KillShell
│   ├── planning_tools.py # TodoWrite, EnterPlanMode, ExitPlanMode, AskUserQuestion
│   └── web_tools.py  # WebFetch, WebSearch
└── subagents/
    ├── base.py       # BaseSubAgent, TaskTool
    ├── explore.py    # ExploreAgent (read-only exploration)
    ├── plan.py       # PlanAgent (design/planning)
    └── bash.py       # BashAgent (command execution)
```

## Critical Patterns

### 1. Working Directory Restriction (file_tools.py)
WriteTool and EditTool **cannot modify files outside working_directory**:
```python
# Blocked:
write_tool._run("/etc/passwd", "hacked")  # Error: Cannot write outside working directory
edit_tool._run("/tmp/../etc/passwd", ...)  # Error: .. escape blocked

# Allowed:
write_tool._run("/project/src/file.py", content)  # OK if working_directory=/project
```
- Uses `is_path_within_directory()` helper that resolves symlinks and `..`
- ReadTool is NOT restricted (reading outside is less dangerous)
- BashTool has separate sandbox restrictions

### 2. Tool Cross-Linking (agent.py:103-112)
Tools have **runtime dependencies** that must be wired at init:
```python
# CORRECT order - dependencies must exist first
read_tool = ReadTool()
write_tool = WriteTool(read_tool=read_tool)  # needs read_tool
edit_tool = EditTool(read_tool=read_tool)    # needs read_tool
bash_tool = BashTool(...)
task_output_tool = TaskOutputTool(bash_tool=bash_tool)  # needs bash_tool
todo_tool = TodoWriteTool(agent_state=self.state)       # needs state
```
**Why:** Write/Edit enforce read-before-edit via shared ReadTool.files_read set.

### 2. TodoWrite Dual Mode
`TodoWriteTool` supports two modes:
- **Replace-all**: Pass `todos` list to replace entire list (for initial planning)
- **Incremental**: Use `add`, `complete`, `start`, `remove` for individual operations

```python
# Replace-all mode (original behavior)
TodoWrite(todos=[...full list...])

# Incremental mode
TodoWrite(add={"content": "New task", "activeForm": "Working on task"})
TodoWrite(complete=0, start=1)  # Mark #0 done, start #1
TodoWrite(remove=2)             # Remove task by index
```

### 3. Plan Mode Restrictions (agent.py:176-189, 274-286)
When `plan_mode.active=True`:
- Only read-only tools available: Read, Glob, Grep, WebFetch, WebSearch, Task, TodoWrite, AskUserQuestion, ExitPlanMode
- Write/Edit only allowed to `plan_mode.plan_file_path`
- Enforced in `_execute_tool_calls()`, not in tools themselves

### 4. System Prompt is Dynamic (agent.py:141-173)
Rebuilt every message with:
- Base prompt (MAIN_SYSTEM_PROMPT)
- Plan mode constraints if active
- Todo guidance
- Environment info (working dir, platform, date, model)

### 5. Subagent Tool Filtering (subagents/base.py)
Tools filtered by exact string match on `tool.name`. Case-sensitive.
- ExploreAgent: `["Glob", "Grep", "Read", "WebFetch", "WebSearch"]`
- PlanAgent: same as Explore
- BashAgent: `["Bash"]` only

## Common Tasks

### Adding a New Tool
1. Create tool class in appropriate `tools/*.py` file
2. Add to `ClaudeCodeAgent._init_tools()` in agent.py
3. Add to `self.all_tools` list
4. If tool needs cross-linking, wire dependencies
5. If tool needs state, pass `agent_state` parameter

### Adding a New Subagent
1. Create in `subagents/new_agent.py` extending `BaseSubAgent`
2. Define `allowed_tools` list (string names)
3. Add to `SUBAGENT_TYPES` mapping in `subagents/base.py`
4. Add system prompt to `SUBAGENT_PROMPTS` in prompts.py

### Modifying State Structure
- State classes in `state.py` use Pydantic
- Changes affect: TodoWriteTool, EnterPlanModeTool, ExitPlanModeTool
- Agent references state via `self.state`

## Non-Obvious Behaviors

| Behavior | Location | Notes |
|----------|----------|-------|
| Read tracking | file_tools.py:ReadTool.files_read | Set of paths, checked by Write/Edit |
| Git safety | bash_tool.py:BashTool._check_git_safety() | Pattern-based blocking |
| Background tasks | bash_tool.py:BashTool.background_tasks | Dict with UUID keys |
| Agent resumption | subagents/base.py:TaskTool.running_agents | Agents kept in memory |
| Absolute paths required | file_tools.py | Read/Write/Edit check is_absolute() |

## Backend System

### Dual Backend Support (agent.py)
Two factory functions create agents:
```python
create_claude_code_agent(api_key, working_directory, sandbox_enabled)  # Anthropic
create_ollama_agent(base_url, model, working_directory, sandbox_enabled)  # Ollama
```
Both return `ClaudeCodeAgent` - the agent is LLM-agnostic, only factories differ.

### TUI Entry Point (tui.py)
**IMPORTANT:** CLI entry point is `main()`, NOT `run_tui()`.
- `main()` - Parses CLI args, then calls `run_tui()`
- `run_tui()` - Loads .env, creates TUI, runs loop
- pyproject.toml points to `claude_code_replica.tui:main`

### Backend Selection Priority
1. CLI flag (`--backend ollama`)
2. Environment variable (`CLAUDE_BACKEND=ollama`)
3. Default (`anthropic`)

### .env File Loading (tui.py:285-286)
Loads from TWO locations:
```python
load_dotenv()  # Current directory
load_dotenv(os.path.join(working_directory, ".env"))  # Working directory
```

## Memory & Token Tracking

### Conversation History (agent.py:83)
```python
self.messages: list = []  # All messages except system prompt
```

### Clearing Context
| Method | Clears Messages | Clears Todos | Resets Tools | Resets Tokens |
|--------|-----------------|--------------|--------------|---------------|
| `reset()` | ✅ | ✅ | ✅ | ✅ |
| `clear_messages()` | ✅ | ❌ | ❌ | ✅ |

### Token Tracking (agent.py:85-89)
```python
self.last_input_tokens: int = 0   # Per-request
self.last_output_tokens: int = 0
self.total_input_tokens: int = 0  # Session cumulative
self.total_output_tokens: int = 0
```
- Tracked in `_track_tokens()` after each LLM call
- Reads from `response.usage_metadata` (LangChain) or `response.response_metadata` (Ollama)
- Access via `agent.get_token_usage()` → dict with all counts

## Testing

```bash
# Run unit tests only
pytest tests/ --ignore=tests/integration/

# Run integration tests (requires Ollama server)
pytest tests/integration/test_ollama.py -v

# Run all tests
pytest

# Run with coverage
pytest --cov=claude_code_replica

# Skip integration tests in CI
pytest -m "not integration"
```

### Integration Test Environment
- Ollama server: `http://o10:11434` (configurable via `OLLAMA_BASE_URL`)
- Default model: `qwen3:32b` (supports tool calling)
- Models WITHOUT tool support: `llama3` (8B) - will fail tool tests

### Test TUI Manually
```bash
# With Ollama (no API key needed)
claude-code-replica --backend ollama --ollama-url http://o10:11434

# With Anthropic
export ANTHROPIC_API_KEY=your-key
claude-code-replica --backend anthropic
```

## See Also
- `claude_code_replica/CLAUDE.md` - Package internals
- `claude_code_replica/tools/CLAUDE.md` - Tool implementation details
- `claude_code_replica/subagents/CLAUDE.md` - Subagent architecture
