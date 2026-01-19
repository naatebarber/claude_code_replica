"""
Tools for Claude Code Replica

My observation: Tools are my primary way of interacting with the world.
Each tool has:
- A name
- A description (critical for the model to understand usage)
- A JSON schema for parameters
- Execution logic

Tools are categorized:
1. File operations (Read, Write, Edit, Glob, Grep)
2. Execution (Bash)
3. Web (WebFetch, WebSearch)
4. Planning (TodoWrite, EnterPlanMode, ExitPlanMode)
5. User interaction (AskUserQuestion)
6. Sub-agents (Task, TaskOutput)
"""

from .file_tools import (
    ReadTool,
    WriteTool,
    EditTool,
    GlobTool,
    GrepTool,
)
from .bash_tool import BashTool
from .planning_tools import TodoWriteTool, EnterPlanModeTool, ExitPlanModeTool
from .web_tools import WebFetchTool, WebSearchTool

__all__ = [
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
]
