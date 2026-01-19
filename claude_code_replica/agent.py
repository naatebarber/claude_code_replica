"""
Main Claude Code Agent Orchestrator

This is the core of my architecture - the main agent loop that:
1. Receives user messages
2. Processes with thinking (interleaved reasoning)
3. Selects and calls tools
4. Manages state (todos, plan mode)
5. Spawns subagents when needed
6. Returns responses

Key observations about my behavior:
- I make parallel tool calls when independent
- I sequence dependent calls
- I never guess missing parameters
- I track tasks with todo list
- I use specialized tools over bash
- I read before editing
"""

from typing import Optional, Callable, Set

# Tools that require user approval before execution
TOOLS_REQUIRING_APPROVAL: Set[str] = {"Edit", "Write", "Bash"}
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    BaseMessage,
    SystemMessage,
    HumanMessage,
    AIMessage,
    ToolMessage
)
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from .state import AgentState
from .prompts import MAIN_SYSTEM_PROMPT, PLAN_MODE_PROMPT, TODO_GUIDANCE
from .tools.file_tools import ReadTool, WriteTool, EditTool, GlobTool, GrepTool
from .tools.bash_tool import BashTool, TaskOutputTool, KillShellTool
from .tools.planning_tools import (
    TodoWriteTool,
    EnterPlanModeTool,
    ExitPlanModeTool,
)
from .tools.web_tools import WebFetchTool, WebSearchTool
from .subagents.base import TaskTool


class AgentConfig(BaseModel):
    """Configuration for the Claude Code agent."""
    working_directory: str = "."
    sandbox_enabled: bool = True
    max_turns_per_message: int = 50
    model_name: str = "claude-opus-4-5-20251101"


class ClaudeCodeAgent:
    """
    The main Claude Code agent.

    My observation about my own loop:
    1. Build system prompt (base + state-dependent parts)
    2. Add conversation history
    3. Add user message
    4. Call LLM with tools
    5. Process tool calls (parallel when possible)
    6. Add results to history
    7. Repeat until no more tool calls
    8. Return final response
    """

    def __init__(
        self,
        llm: BaseChatModel,
        config: Optional[AgentConfig] = None
    ):
        self.llm = llm
        self.config = config or AgentConfig()
        self.state = AgentState(working_directory=self.config.working_directory)

        # Initialize tools with proper linking
        self._init_tools()

        # Conversation history
        self.messages: list = []

        # Token tracking
        self.last_input_tokens: int = 0
        self.last_output_tokens: int = 0
        self.total_input_tokens: int = 0
        self.total_output_tokens: int = 0

        # Optional callback for tool call visibility (used by TUI)
        self.on_tool_call: Optional[Callable[[str, dict], None]] = None

        # Optional callback for tool approval (used by TUI)
        # Takes (tool_name, tool_args) and returns True to approve, False to reject
        self.on_tool_approval: Optional[Callable[[str, dict], bool]] = None

    def _init_tools(self) -> None:
        """
        Initialize all tools with proper cross-references.

        My observation: Tools need to share state:
        - Write/Edit need reference to Read (for read-before-edit)
        - Planning tools need agent state
        - Task tool needs LLM and tool list
        """
        # File tools
        self.read_tool = ReadTool()
        self.write_tool = WriteTool(
            read_tool=self.read_tool,
            working_directory=self.config.working_directory
        )
        self.edit_tool = EditTool(
            read_tool=self.read_tool,
            working_directory=self.config.working_directory
        )
        self.glob_tool = GlobTool()
        self.grep_tool = GrepTool()

        # Bash tools
        self.bash_tool = BashTool(
            sandbox_enabled=self.config.sandbox_enabled,
            working_directory=self.config.working_directory
        )
        self.task_output_tool = TaskOutputTool(bash_tool=self.bash_tool)
        self.kill_shell_tool = KillShellTool(bash_tool=self.bash_tool)

        # Planning tools
        self.todo_tool = TodoWriteTool(agent_state=self.state)
        self.enter_plan_tool = EnterPlanModeTool(agent_state=self.state)
        self.exit_plan_tool = ExitPlanModeTool(agent_state=self.state)

        # Web tools
        self.web_fetch_tool = WebFetchTool()
        self.web_search_tool = WebSearchTool()

        # Collect all tools
        self.all_tools = [
            self.read_tool,
            self.write_tool,
            self.edit_tool,
            self.glob_tool,
            self.grep_tool,
            self.bash_tool,
            self.task_output_tool,
            self.kill_shell_tool,
            self.todo_tool,
            self.enter_plan_tool,
            self.exit_plan_tool,
            self.web_fetch_tool,
            self.web_search_tool,
        ]

        # Task tool for subagents (needs LLM and tools)
        self.task_tool = TaskTool(llm=self.llm, tools=self.all_tools)
        self.all_tools.append(self.task_tool)

    def _build_system_prompt(self) -> str:
        """
        Build the system prompt based on current state.

        My observation: The prompt is dynamic:
        - Base instructions always present
        - Plan mode adds constraints
        - Todo guidance when relevant
        - Environment info appended
        """
        prompt = MAIN_SYSTEM_PROMPT

        # Add plan mode constraints if active
        if self.state.plan_mode.active:
            prompt += "\n\n" + PLAN_MODE_PROMPT.format(
                plan_file_path=self.state.plan_mode.plan_file_path
            )

        # Add todo guidance
        prompt += "\n\n" + TODO_GUIDANCE

        # Add environment info
        import os
        from datetime import datetime
        prompt += f"""

# Environment
Working directory: {self.config.working_directory}
Platform: {os.name}
Date: {datetime.now().strftime('%Y-%m-%d')}
Model: {self.config.model_name}
"""

        return prompt

    def _get_available_tools(self) -> list[BaseTool]:
        """
        Get tools available in current state.

        My observation: In plan mode, I can only use read-only tools.
        """
        if self.state.plan_mode.active:
            read_only_tools = [
                "Read", "Glob", "Grep", "WebFetch", "WebSearch",
                "Task", "TodoWrite", "ExitPlanMode"
            ]
            return [t for t in self.all_tools if t.name in read_only_tools]

        return self.all_tools

    def process_message(self, user_message: str) -> str:
        """
        Process a user message and return the response.

        This is my main loop. Key behaviors:
        1. Add system message with current state
        2. Add user message
        3. Loop: call LLM, execute tools, add results
        4. Return final text response
        """
        # Build messages
        messages: list[BaseMessage] = [
            SystemMessage(content=self._build_system_prompt())
        ]

        # Add conversation history (but not old system messages)
        for msg in self.messages:
            if not isinstance(msg, SystemMessage):
                messages.append(msg)

        # Add new user message
        messages.append(HumanMessage(content=user_message))

        turns = 0
        final_response = ""

        # Reset per-message token counts
        self.last_input_tokens = 0
        self.last_output_tokens = 0

        while turns < self.config.max_turns_per_message:
            turns += 1

            # Get available tools
            tools = self._get_available_tools()

            # Call LLM
            response = self.llm.bind_tools(tools).invoke(messages)
            messages.append(response)

            # Track token usage from response metadata
            self._track_tokens(response)

            # Check for tool calls
            if hasattr(response, 'tool_calls') and response.tool_calls:
                # Execute tool calls (potentially in parallel)
                tool_results = self._execute_tool_calls(response.tool_calls)

                # Add results to messages
                for tool_call, result in zip(response.tool_calls, tool_results):
                    messages.append(ToolMessage(
                        content=result,
                        tool_call_id=tool_call['id']
                    ))
            else:
                # No tool calls - agent is done
                content = response.content
                final_response = content if isinstance(content, str) else str(content) if content else ""
                break

        # Update conversation history
        self.messages = messages[1:]  # Exclude system message

        return final_response

    def _track_tokens(self, response) -> None:
        """Extract and track token usage from LLM response."""
        # Try usage_metadata first (LangChain standard)
        if hasattr(response, 'usage_metadata') and response.usage_metadata:
            usage = response.usage_metadata
            input_tokens = usage.get('input_tokens', 0)
            output_tokens = usage.get('output_tokens', 0)
        # Try response_metadata (Ollama/other providers)
        elif hasattr(response, 'response_metadata') and response.response_metadata:
            metadata = response.response_metadata
            input_tokens = metadata.get('prompt_eval_count', 0) or metadata.get('input_tokens', 0)
            output_tokens = metadata.get('eval_count', 0) or metadata.get('output_tokens', 0)
        else:
            return

        self.last_input_tokens += input_tokens
        self.last_output_tokens += output_tokens
        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens

    def _execute_tool_calls(self, tool_calls: list) -> list[str]:
        """
        Execute tool calls.

        My observation: I execute independent calls in parallel.
        This is a simplification - in production, would use async.
        """
        results = []

        for tool_call in tool_calls:
            tool_name = tool_call.get('name')
            tool_args = tool_call.get('args', {})

            # Find the tool
            tool = None
            for t in self.all_tools:
                if t.name == tool_name:
                    tool = t
                    break

            if tool is None:
                results.append(f"Error: Tool not found: {tool_name}")
                continue

            # Check plan mode restrictions
            if self.state.plan_mode.active:
                if tool_name in ["Write", "Edit", "NotebookEdit"]:
                    # Check if it's the plan file
                    file_path = tool_args.get("file_path", "")
                    if not self.state.plan_mode.can_write_file(file_path):
                        results.append(
                            f"Error: Cannot write to {file_path} in plan mode. "
                            f"Only {self.state.plan_mode.plan_file_path} is writable."
                        )
                        continue

            # Notify callback if set (for TUI visibility)
            if self.on_tool_call:
                self.on_tool_call(tool_name, tool_args)

            # Check approval for dangerous tools
            if tool_name in TOOLS_REQUIRING_APPROVAL:
                if self.on_tool_approval:
                    approved = self.on_tool_approval(tool_name, tool_args)
                    if not approved:
                        results.append(f"User rejected {tool_name} operation.")
                        continue

            # Execute the tool
            try:
                result = tool.invoke(tool_args)
                results.append(str(result))
            except Exception as e:
                results.append(f"Error executing {tool_name}: {e}")

        return results

    def reset(self) -> None:
        """Reset the agent state and conversation."""
        self.state = AgentState(working_directory=self.config.working_directory)
        self.messages = []
        self._init_tools()

    def clear_messages(self) -> None:
        """Clear conversation history only (keeps todos and state)."""
        self.messages = []
        # Reset token counts when clearing context
        self.last_input_tokens = 0
        self.last_output_tokens = 0
        self.total_input_tokens = 0
        self.total_output_tokens = 0

    def get_message_count(self) -> int:
        """Get the number of messages in conversation history."""
        return len(self.messages)

    def get_token_usage(self) -> dict:
        """Get token usage statistics."""
        return {
            "last_input": self.last_input_tokens,
            "last_output": self.last_output_tokens,
            "last_total": self.last_input_tokens + self.last_output_tokens,
            "total_input": self.total_input_tokens,
            "total_output": self.total_output_tokens,
            "total": self.total_input_tokens + self.total_output_tokens,
        }

    def get_todo_summary(self) -> str:
        """Get a summary of current todos."""
        todos = self.state.todos.items
        if not todos:
            return "No todos."

        lines = []
        for i, todo in enumerate(todos, 1):
            status_icon = {
                "pending": "⬜",
                "in_progress": "🔄",
                "completed": "✅"
            }.get(todo.status.value, "?")
            lines.append(f"{status_icon} {i}. {todo.content}")

        return "\n".join(lines)


def create_claude_code_agent(
    api_key: str,
    working_directory: str = ".",
    sandbox_enabled: bool = True
) -> ClaudeCodeAgent:
    """
    Factory function to create a Claude Code agent.

    Usage:
    ```python
    from claude_code_replica import create_claude_code_agent

    agent = create_claude_code_agent(
        api_key="your-api-key",
        working_directory="/path/to/project"
    )

    response = agent.process_message("What files are in this directory?")
    print(response)
    ```
    """
    from langchain_anthropic import ChatAnthropic
    from pydantic import SecretStr

    llm = ChatAnthropic(
        model_name="claude-opus-4-5-20251101",
        api_key=SecretStr(api_key),
        timeout=None,
        stop=None,
    )

    config = AgentConfig(
        working_directory=working_directory,
        sandbox_enabled=sandbox_enabled
    )

    return ClaudeCodeAgent(llm=llm, config=config)


def create_ollama_agent(
    base_url: str = "http://localhost:11434",
    model: str = "llama3",
    working_directory: str = ".",
    sandbox_enabled: bool = True
) -> ClaudeCodeAgent:
    """
    Factory function to create a Claude Code agent using Ollama.

    Requires the ollama extra: pip install claude-code-replica[ollama]

    Usage:
    ```python
    from claude_code_replica import create_ollama_agent

    agent = create_ollama_agent(
        base_url="http://localhost:11434",
        model="llama3",
        working_directory="/path/to/project"
    )

    response = agent.process_message("What files are in this directory?")
    print(response)
    ```

    Args:
        base_url: Ollama server URL. Default: http://localhost:11434
        model: Model name to use. Default: llama3
        working_directory: Directory for file operations. Default: current dir
        sandbox_enabled: Whether to sandbox bash commands. Default: True

    Returns:
        ClaudeCodeAgent configured to use Ollama
    """
    try:
        from langchain_ollama import ChatOllama
    except ImportError:
        raise ImportError(
            "langchain-ollama is required for Ollama support. "
            "Install it with: pip install claude-code-replica[ollama]"
        )

    llm = ChatOllama(
        base_url=base_url,
        model=model,
    )

    config = AgentConfig(
        working_directory=working_directory,
        sandbox_enabled=sandbox_enabled,
        model_name=model
    )

    return ClaudeCodeAgent(llm=llm, config=config)
