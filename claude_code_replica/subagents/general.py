"""
General Purpose Subagent

A subagent with access to all tools (except Task to avoid recursion).
Used for complex tasks that need full capabilities.
"""

from .base import BaseSubAgent, SubAgentConfig


class GeneralPurposeAgent(BaseSubAgent):
    """
    General purpose agent with full tool access.

    Use for:
    - Complex multi-step tasks
    - Tasks requiring multiple tool types
    - When you need both read and write capabilities
    """

    def __init__(self, llm, tools):
        # All tools except Task (avoid recursion)
        allowed = [t.name for t in tools if t.name != "Task"]

        config = SubAgentConfig(
            name="GeneralPurpose",
            description="Full-capability agent for complex tasks",
            system_prompt=self.get_system_prompt(),
            allowed_tools=allowed,
            has_context_access=True,
            max_turns=25
        )
        super().__init__(llm, tools, config)

    def get_system_prompt(self) -> str:
        return """You are a general-purpose agent with full tool access.

Your capabilities:
- Read, Write, Edit files
- Search with Glob and Grep
- Execute Bash commands
- Manage todos
- Fetch web content

Guidelines:
- Read files before editing them
- Use absolute paths for file operations
- Be thorough but efficient
- Report what you accomplished when done

Complete the task given to you and return a summary of what you did."""
