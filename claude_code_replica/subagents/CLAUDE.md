# Subagent System - Engineering Notes

## Overview

Subagents are specialized autonomous workers spawned via `TaskTool`. They run isolated message loops with filtered tool access.

## Architecture

```
TaskTool.invoke(prompt, subagent_type, ...)
    │
    ▼
┌─────────────────────────────────────┐
│         BaseSubAgent                │
│  ┌───────────────────────────────┐ │
│  │ Filter tools by allowed_tools │ │
│  └───────────────────────────────┘ │
│                 │                   │
│                 ▼                   │
│  ┌───────────────────────────────┐ │
│  │   Autonomous message loop     │ │
│  │   (up to max_turns)           │ │
│  └───────────────────────────────┘ │
│                 │                   │
│                 ▼                   │
│         Return final result         │
└─────────────────────────────────────┘
```

## Agent Types

| Type | File | allowed_tools | max_turns | Purpose |
|------|------|---------------|-----------|---------|
| Explore | explore.py | Glob, Grep, Read, WebFetch, WebSearch | 15 | Codebase exploration |
| Plan | plan.py | Glob, Grep, Read, WebFetch, WebSearch | 20 | Design/planning |
| Bash | bash.py | Bash | 10 | Command execution |

## base.py - Core Classes

### BaseSubAgent (Abstract)
```python
class BaseSubAgent:
    llm: BaseChatModel
    tools: list[BaseTool]
    allowed_tools: list[str]  # Tool names (exact match)
    max_turns: int
    agent_id: str  # UUID for resumption

    def run(self, prompt: str, conversation_context: list = None) -> str:
        # 1. Build system prompt
        # 2. Filter tools to allowed_tools
        # 3. Loop: invoke LLM, execute tools, until done or max_turns
        # 4. Return final response
```

**Tool Filtering:**
```python
filtered_tools = [t for t in self.tools if t.name in self.allowed_tools]
```
This is **exact string match** on `tool.name`. Case-sensitive.

### TaskTool
```python
class TaskTool(BaseTool):
    llm: BaseChatModel
    tools: list[BaseTool]
    running_agents: dict = {}  # {agent_id: BaseSubAgent}

    # Args:
    #   prompt: str
    #   subagent_type: str (e.g., "Explore", "Plan", "Bash")
    #   description: str
    #   run_in_background: bool = False
    #   resume: str = None  # agent_id to resume
    #   model: str = None   # override model
    #   max_turns: int = None
```

**Subagent Type Mapping** (in base.py):
```python
SUBAGENT_TYPES = {
    "Explore": ExploreAgent,
    "Plan": PlanAgent,
    "Bash": BashAgent,
}
```

**Background Execution:**
- If `run_in_background=True`: starts agent in thread, returns immediately with agent_id
- Output written to temp file
- Use `TaskOutput` tool to retrieve results

**Resumption:**
- Pass `resume=agent_id` to continue previous agent
- Agent context preserved in `running_agents` dict
- Useful for multi-turn autonomous tasks

## Specialized Agents

### ExploreAgent (explore.py)
```python
class ExploreAgent(BaseSubAgent):
    allowed_tools = ["Glob", "Grep", "Read", "WebFetch", "WebSearch"]
    max_turns = 15
```
Use for: finding files, searching code, understanding structure.

### PlanAgent (plan.py)
```python
class PlanAgent(BaseSubAgent):
    allowed_tools = ["Glob", "Grep", "Read", "WebFetch", "WebSearch"]
    max_turns = 20
```
Use for: designing implementations, creating plans before coding.

### BashAgent (bash.py)
```python
class BashAgent(BaseSubAgent):
    allowed_tools = ["Bash"]
    max_turns = 10
```
Use for: running builds, tests, git operations.

## Adding a New Subagent

1. **Create agent file** (`subagents/my_agent.py`):
```python
from .base import BaseSubAgent

class MyAgent(BaseSubAgent):
    allowed_tools = ["Tool1", "Tool2"]  # Exact tool.name strings
    max_turns = 15

    def get_system_prompt(self) -> str:
        return "You are a specialized agent for..."
```

2. **Register in base.py:**
```python
from .my_agent import MyAgent

SUBAGENT_TYPES = {
    "Explore": ExploreAgent,
    "Plan": PlanAgent,
    "Bash": BashAgent,
    "MyAgent": MyAgent,  # Add here
}
```

3. **Add system prompt** (`prompts.py`):
```python
SUBAGENT_PROMPTS = {
    # ...existing...
    "MyAgent": """You are a specialized agent for...""",
}
```

## Common Pitfalls

1. **Tool name mismatch** - `allowed_tools` must match `tool.name` exactly
2. **Forgetting to register** - New agents need entry in `SUBAGENT_TYPES`
3. **Memory accumulation** - `running_agents` keeps agents in memory indefinitely
4. **No tool cross-linking** - Subagents get references to same tool instances as main agent
5. **Context limitations** - `conversation_context` is optional, subagent may lack history

## Interaction Patterns

**From main agent (via TaskTool):**
```python
# Quick exploration
TaskTool.invoke({
    "prompt": "Find all API endpoints",
    "subagent_type": "Explore",
    "description": "Find API endpoints"
})

# Background task
TaskTool.invoke({
    "prompt": "Run full test suite",
    "subagent_type": "Bash",
    "run_in_background": True,
    "description": "Run tests"
})

# Resume previous agent
TaskTool.invoke({
    "prompt": "Continue with the next step",
    "resume": "agent-uuid-here",
    "description": "Continue exploration"
})
```

## When to Spawn Agents

### Agent vs Direct Tool Decision

| Situation | Use Agent | Use Direct Tool |
|-----------|-----------|-----------------|
| "Where is X defined?" | No | Grep directly |
| "How does X work?" | Explore agent | No |
| "Find all files matching Y" | No | Glob directly |
| "Understand the codebase structure" | Explore agent | No |
| "Run tests and fix failures" | Bash agent (background) | No |
| "Single git command" | No | Bash directly |

**Rule of thumb:** Use agents for open-ended exploration requiring multiple steps. Use direct tools for specific, known queries.

### Prompt Engineering for Agents

**Effective prompts include:**
- Specific goal ("Find all API route handlers")
- Scope constraints ("Only in src/api directory")
- Output format ("List file paths with brief descriptions")

**Avoid vague prompts:**
- "Look at the code" → too open-ended
- "Understand everything" → no clear stopping point

**Context to provide:**
- What you already know (saves re-exploration)
- What files to start from (if known)
- What format of answer you need
