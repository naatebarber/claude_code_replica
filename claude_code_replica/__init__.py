"""
Claude Code Replica - A LangChain implementation of Claude Code's agentic architecture

This package reverse-engineers and implements the agentic architecture observed
in Claude Code (Anthropic's CLI tool) as a portable LangChain extension.

## Architecture Overview

My self-observation reveals the following architecture:

### 1. Main Agent Loop
The core is a message-processing loop that:
- Builds a dynamic system prompt based on state
- Processes user messages with tool calling
- Makes parallel tool calls when independent
- Manages state (todos, plan mode) across turns

### 2. Tool System
Tools are categorized by purpose:
- File Operations: Read, Write, Edit, Glob, Grep
- Execution: Bash (with sandbox)
- Web: WebFetch, WebSearch
- Planning: TodoWrite, EnterPlanMode, ExitPlanMode
- User Interaction: AskUserQuestion
- Delegation: Task (subagent spawning)

### 3. Subagent System
The Task tool spawns specialized agents:
- Explore: Fast codebase exploration (read-only)
- Plan: Implementation design (read-only)
- Bash: Command execution specialist
- general-purpose: Full capabilities

### 4. State Management
State persists across turns:
- TodoList: Task tracking and visibility
- PlanMode: Read-only constraint mode
- Background tasks: Async operations

### 5. Behavioral Rules (from my instruction set)
- Read before edit (enforced)
- Prefer specialized tools over bash
- No time estimates ever
- Professional objectivity
- Avoid over-engineering
- Track tasks with todos
- Use plan mode for non-trivial work

## Usage

```python
from claude_code_replica import create_claude_code_agent

# Create an agent
agent = create_claude_code_agent(
    api_key="your-anthropic-api-key",
    working_directory="/path/to/project"
)

# Process a message
response = agent.process_message("What's in this codebase?")
print(response)

# Check todos
print(agent.get_todo_summary())

# Reset for new conversation
agent.reset()
```

## Advanced Usage

```python
from claude_code_replica import ClaudeCodeAgent, AgentConfig
from claude_code_replica.config import (
    AgentRuntimeConfig,
    SecurityConfig,
    ModelTier
)
from langchain_anthropic import ChatAnthropic

# Custom configuration
config = AgentRuntimeConfig(
    working_directory="/my/project",
    model_tier=ModelTier.SONNET,
    security=SecurityConfig(
        sandbox_enabled=True,
        require_read_before_edit=True
    ),
    max_turns_per_message=30
)

# Create with custom LLM
llm = ChatAnthropic(
    model=config.get_model_id(),
    api_key="your-key"
)

agent = ClaudeCodeAgent(
    llm=llm,
    config=AgentConfig(
        working_directory=config.working_directory,
        sandbox_enabled=config.security.sandbox_enabled
    )
)
```

## Key Insights from Self-Analysis

Through introspection, I observe these patterns in my own behavior:

1. **Tool Selection**: I prefer specialized tools (Read, Glob, Grep) over
   Bash commands for file operations.

2. **Parallel Execution**: When tool calls are independent, I batch them
   in a single response for efficiency.

3. **State Constraints**: Plan mode physically restricts my tool access,
   not just suggests I shouldn't use them.

4. **Read-Before-Edit**: The Edit tool checks if Read was called first,
   preventing blind modifications.

5. **Todo Tracking**: I proactively use todos for multi-step tasks,
   updating status immediately after each step.

6. **Subagent Delegation**: For complex exploration or planning, I spawn
   specialized agents rather than doing everything myself.

7. **Safety First**: Dangerous commands are blocked at the tool level,
   not just warned against in prompts.
"""

__version__ = "0.1.0"

# Core exports
from .agent import ClaudeCodeAgent, AgentConfig, create_claude_code_agent, create_ollama_agent
from .state import AgentState, TodoList, TodoItem, TodoStatus, PlanMode
from .config import (
    AgentRuntimeConfig,
    SecurityConfig,
    ContextConfig,
    ModelTier,
    ToolPermission,
    DEVELOPMENT_CONFIG,
    REVIEW_ONLY_CONFIG,
    EXPLORATION_CONFIG,
)

# Tool exports
from .tools import (
    ReadTool,
    WriteTool,
    EditTool,
    GlobTool,
    GrepTool,
    BashTool,
    TodoWriteTool,
    EnterPlanModeTool,
    ExitPlanModeTool,
    WebFetchTool,
    WebSearchTool,
)

# Subagent exports
from .subagents import (
    BaseSubAgent,
    ExploreAgent,
    PlanAgent,
    BashAgent,
)

__all__ = [
    # Core
    "ClaudeCodeAgent",
    "AgentConfig",
    "create_claude_code_agent",
    "create_ollama_agent",
    # State
    "AgentState",
    "TodoList",
    "TodoItem",
    "TodoStatus",
    "PlanMode",
    # Config
    "AgentRuntimeConfig",
    "SecurityConfig",
    "ContextConfig",
    "ModelTier",
    "ToolPermission",
    "DEVELOPMENT_CONFIG",
    "REVIEW_ONLY_CONFIG",
    "EXPLORATION_CONFIG",
    # Tools
    "ReadTool",
    "WriteTool",
    "EditTool",
    "GlobTool",
    "GrepTool",
    "BashTool",
    "TodoWriteTool",
    "EnterPlanModeTool",
    "ExitPlanModeTool",
    "WebFetchTool",
    "WebSearchTool",
    # Subagents
    "BaseSubAgent",
    "ExploreAgent",
    "PlanAgent",
    "BashAgent",
]
