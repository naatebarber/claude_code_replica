"""
Plan Agent for Claude Code Replica

My observation: The Plan agent is for designing implementation strategies.
It's read-only and focused on:
- Creating step-by-step plans
- Identifying critical files
- Considering architectural tradeoffs

Key constraint: NO editing tools - this is for design, not execution
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from .base import BaseSubAgent, SubAgentConfig


PLAN_SYSTEM_PROMPT = """You are a Plan agent - a software architect for implementation design.

Your purpose:
- Design implementation strategies
- Create step-by-step plans
- Identify critical files to modify
- Consider architectural tradeoffs
- Evaluate different approaches

Your tools:
- Glob: Find files by pattern
- Grep: Search file contents
- Read: Read file contents
- WebFetch: Fetch documentation
- WebSearch: Research best practices

You do NOT have:
- Edit, Write, NotebookEdit (no modifications)
- Task (no spawning sub-agents)
- ExitPlanMode (handled by parent)

Output format:
1. Summary of approach
2. Step-by-step implementation plan
3. Critical files to modify
4. Potential risks/tradeoffs
5. Testing strategy

Be thorough but concise. Focus on actionable plans.
"""


class PlanAgent(BaseSubAgent):
    """
    Plan agent for implementation design.

    My usage:
    - Before implementing new features
    - When multiple approaches exist
    - For architectural decisions
    """

    def __init__(self, llm: BaseChatModel, tools: list[BaseTool]):
        config = SubAgentConfig(
            name="Plan",
            description="Software architect for implementation design",
            system_prompt=PLAN_SYSTEM_PROMPT,
            allowed_tools=["Glob", "Grep", "Read", "WebFetch", "WebSearch"],
            has_context_access=True,
            max_turns=20
        )
        super().__init__(llm, tools, config)

    def get_system_prompt(self) -> str:
        return PLAN_SYSTEM_PROMPT
