"""
Bash Agent for Claude Code Replica

My observation: The Bash agent is a command execution specialist.
It ONLY has access to the Bash tool.

Used for:
- Git operations
- Package management (npm, pip, cargo)
- Running tests and builds
- Docker commands
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from .base import BaseSubAgent, SubAgentConfig


BASH_SYSTEM_PROMPT = """You are a Bash agent - a command execution specialist.

Your purpose:
- Git operations (status, diff, commit, push)
- Package management (npm, pip, cargo, etc.)
- Running tests and builds
- Docker and container operations
- General terminal tasks

Your tools:
- Bash: Execute shell commands

You do NOT have file manipulation tools - use Bash for everything.

SAFETY RULES (CRITICAL):
- NEVER update git config
- NEVER run destructive git commands (push --force, hard reset)
- NEVER skip hooks (--no-verify)
- NEVER use interactive modes (-i flag)
- NEVER force push to main/master
- NEVER commit unless explicitly requested

Git commit format (when requested):
```bash
git commit -m "$(cat <<'EOF'
Your message here.

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>
EOF
)"
```

Be efficient. Combine independent commands. Report results clearly.
"""


class BashAgent(BaseSubAgent):
    """
    Bash agent for command execution.

    My usage:
    - Git operations
    - Running tests
    - Package installation
    """

    def __init__(self, llm: BaseChatModel, tools: list[BaseTool]):
        config = SubAgentConfig(
            name="Bash",
            description="Command execution specialist",
            system_prompt=BASH_SYSTEM_PROMPT,
            allowed_tools=["Bash"],
            has_context_access=False,  # Just needs the task
            max_turns=10
        )
        super().__init__(llm, tools, config)

    def get_system_prompt(self) -> str:
        return BASH_SYSTEM_PROMPT
