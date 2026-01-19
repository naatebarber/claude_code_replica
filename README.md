# Claude Code Replica

A LangChain implementation of Claude Code's agentic architecture for learning and experimentation.

## Features

- **Multiple Backends**: Supports both Anthropic (Claude) and Ollama (local models)
- **Agentic Loop**: Iterative tool calling with automatic state management
- **File Operations**: Read, Write, Edit, Glob, Grep with safety constraints
- **Bash Execution**: Sandboxed command execution with git safety checks
- **Planning Tools**: Todo tracking, plan mode, user interaction
- **Subagents**: Specialized agents for exploration, planning, and bash tasks
- **Terminal UI**: Interactive shell with backend selection and `.env` configuration

## Installation

```bash
# Clone the repository
git clone https://github.com/your-org/claude-code-replica.git
cd claude-code-replica

# Install package (includes TUI and both Anthropic/Ollama backends)
pip install -e .

# Install with dev tools
pip install -e ".[dev]"
```

## Quick Start

### Python API

```python
# Using Anthropic (Claude)
from claude_code_replica import create_claude_code_agent

agent = create_claude_code_agent(
    api_key="your-anthropic-api-key",
    working_directory="/path/to/project"
)

# Using Ollama (local models)
from claude_code_replica import create_ollama_agent

agent = create_ollama_agent(
    base_url="http://localhost:11434",
    model="qwen3:32b",  # or llama3.2, mistral, etc.
    working_directory="/path/to/project"
)

# Process a message
response = agent.process_message("What files are in this directory?")
print(response)

# Check todos
print(agent.get_todo_summary())

# Reset state
agent.reset()
```

### Terminal UI

The TUI supports both Anthropic and Ollama backends, configurable via environment variables, `.env` file, or command line arguments.

**Using a `.env` file (recommended):**
```bash
# .env
CLAUDE_BACKEND=ollama          # or "anthropic"
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:32b
ANTHROPIC_API_KEY=your-key     # required for anthropic backend
```

```bash
# Run TUI (reads from .env)
claude-code-replica
```

**Using command line arguments:**
```bash
# With Ollama
claude-code-replica --backend ollama --ollama-url http://localhost:11434 --ollama-model qwen3:32b

# With Anthropic
export ANTHROPIC_API_KEY=your-key
claude-code-replica --backend anthropic

# With custom working directory
claude-code-replica -d /path/to/project
```

**TUI Commands:**
- `/quit` or `/exit` - Exit the TUI
- `/reset` - Full reset (conversation, todos, tools)
- `/clear` - Clear conversation only (keeps todos, frees context)
- `/tokens` - Show token usage statistics
- `/todos` - Show current todo list
- `/verbose` - Toggle tool call visibility
- `/help` - Show help

**Token Tracking:**

The TUI displays token usage after each response:
```
Tokens: 1,234 in / 567 out (1,801 total) | Session: 5,432
```

Use `/clear` to free up context when approaching the model's limit (no automatic summarization like Claude Code).

## Architecture

```
claude_code_replica/
├── agent.py          # Main ClaudeCodeAgent orchestrator
├── state.py          # AgentState, TodoList, PlanMode
├── config.py         # Configuration and model settings
├── prompts.py        # System prompts and guidance
├── tui.py            # Terminal user interface
├── tools/
│   ├── file_tools.py    # Read, Write, Edit, Glob, Grep
│   ├── bash_tool.py     # Bash, TaskOutput, KillShell
│   ├── planning_tools.py # TodoWrite, PlanMode tools
│   └── web_tools.py     # WebFetch, WebSearch
└── subagents/
    ├── base.py       # BaseSubAgent, TaskTool
    ├── explore.py    # Exploration agent
    ├── plan.py       # Planning agent
    └── bash.py       # Bash execution agent
```

## Key Concepts

### Tool Safety

- **Read-before-edit**: Write/Edit tools require files to be Read first
- **Absolute paths**: All file operations require absolute paths
- **Git safety**: Dangerous git commands are blocked (force push, hard reset, etc.)
- **Sandbox mode**: Optional sandboxing for bash commands

### Plan Mode

When plan mode is active:
- Only read-only tools are available
- Write/Edit only allowed to the designated plan file
- Used for exploration and design before implementation

### Todo Tracking

The agent maintains a todo list for complex tasks:
- Tasks have three states: pending, in_progress, completed
- Only one task should be in_progress at a time
- Helps track multi-step operations

### Subagents

Specialized agents can be spawned for specific tasks:
- **Explore**: Codebase exploration (read-only)
- **Plan**: Implementation planning (read-only)
- **Bash**: Command execution

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `CLAUDE_BACKEND` | Backend to use: `anthropic` or `ollama` | `anthropic` |
| `ANTHROPIC_API_KEY` | API key for Anthropic backend | (required for anthropic) |
| `OLLAMA_BASE_URL` | Ollama server URL | `http://localhost:11434` |
| `OLLAMA_MODEL` | Ollama model name | `qwen3:32b` |

These can be set in a `.env` file in your working directory.

### Advanced Configuration

```python
from claude_code_replica import ClaudeCodeAgent, AgentConfig

config = AgentConfig(
    working_directory="/path/to/project",
    sandbox_enabled=True,
    max_turns_per_message=50,
    model_name="claude-opus-4-5-20251101"
)

agent = ClaudeCodeAgent(llm=your_llm, config=config)
```

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run with coverage
pytest --cov=claude_code_replica

# Format code
black .

# Lint
ruff check .

# Type check
mypy claude_code_replica
```

## Engineering Notes

For Claude instances working on this codebase, see:
- `CLAUDE.md` - Architecture overview and quick reference
- `claude_code_replica/CLAUDE.md` - Package internals
- `claude_code_replica/tools/CLAUDE.md` - Tool implementation details
- `claude_code_replica/subagents/CLAUDE.md` - Subagent system

## License

MIT
