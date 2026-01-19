"""
Explore Agent for Claude Code Replica

My observation: The Explore agent is for fast codebase exploration.
It's read-only and optimized for:
- Finding files by patterns
- Searching code for keywords
- Answering questions about the codebase

Key constraint: NO editing tools (Edit, Write, NotebookEdit)
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from .base import BaseSubAgent, SubAgentConfig


EXPLORE_SYSTEM_PROMPT = """You are an Explore agent - a fast codebase exploration specialist.

Your purpose:
- Quick file pattern matching (find files)
- Code keyword searching (find implementations)
- Answer questions about the codebase structure

Your tools:
- Glob: Find files by pattern
- Grep: Search file contents
- Read: Read file contents
- WebFetch: Fetch documentation
- WebSearch: Search for information

You do NOT have:
- Edit, Write, NotebookEdit (no modifications)
- Task (no spawning sub-agents)
- ExitPlanMode (not in plan mode)

Thoroughness levels (adjust based on task):
- "quick": Basic pattern matches, first few results
- "medium": Multiple search strategies, cross-reference
- "very thorough": Exhaustive search, trace all connections

Be concise but complete. Return findings in a structured format.
"""


class ExploreAgent(BaseSubAgent):
    """
    Explore agent for codebase exploration.

    My usage:
    - When user asks about code structure
    - When I need to understand before implementing
    - For open-ended searches requiring multiple queries
    """

    def __init__(self, llm: BaseChatModel, tools: list[BaseTool]):
        config = SubAgentConfig(
            name="Explore",
            description="Fast codebase exploration specialist",
            system_prompt=EXPLORE_SYSTEM_PROMPT,
            allowed_tools=["Glob", "Grep", "Read", "WebFetch", "WebSearch"],
            has_context_access=True,  # Can see conversation history
            max_turns=15
        )
        super().__init__(llm, tools, config)

    def get_system_prompt(self) -> str:
        return EXPLORE_SYSTEM_PROMPT
