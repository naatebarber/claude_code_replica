"""
Subagent System for Claude Code Replica

My observation: I can spawn specialized agents via the Task tool.
Each agent type has:
- Different tool access
- Different system prompts
- Specific purposes

Agent types:
- Bash: Command execution only
- Explore: Fast codebase exploration (read-only)
- Plan: Architectural design (read-only)
- general-purpose: Full capabilities

Key patterns:
- Agents can run in background
- Agents can be resumed with previous context
- Multiple agents can run in parallel
- Agent results come back as a single message
"""

from .base import BaseSubAgent
from .explore import ExploreAgent
from .plan import PlanAgent
from .bash import BashAgent

__all__ = [
    "BaseSubAgent",
    "ExploreAgent",
    "PlanAgent",
    "BashAgent",
]
