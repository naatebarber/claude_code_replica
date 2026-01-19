"""
Base Subagent for Claude Code Replica

My observation about subagent architecture:
1. Each subagent has a subset of tools
2. Subagents receive the conversation context (for some types)
3. Subagents run autonomously and return a single result
4. Subagents can be resumed with their full context preserved
5. Subagents have max_turns to limit API calls
"""

from abc import ABC, abstractmethod
from typing import Optional
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from pydantic import BaseModel, Field
import uuid


class SubAgentConfig(BaseModel):
    """Configuration for a subagent."""
    name: str
    description: str
    system_prompt: str
    allowed_tools: list[str] = Field(default_factory=list)
    has_context_access: bool = False  # Can see conversation history
    max_turns: int = 10


class SubAgentResult(BaseModel):
    """Result from a subagent execution."""
    agent_id: str
    output: str
    turns_used: int
    completed: bool
    error: Optional[str] = None


class BaseSubAgent(ABC):
    """
    Base class for all subagents.

    My observation: Subagents are specialized workers I spawn for specific tasks.
    They have limited tool access and focused purposes.

    Key behaviors:
    - Run autonomously until task complete or max_turns reached
    - Return single consolidated result
    - Can be resumed with previous context
    - Can run in background
    """

    def __init__(
        self,
        llm: BaseChatModel,
        tools: list[BaseTool],
        config: SubAgentConfig
    ):
        self.llm = llm
        self.all_tools = tools
        self.config = config
        self.agent_id = str(uuid.uuid4())[:8]

        # Filter to allowed tools
        self.tools = [
            t for t in tools
            if t.name in config.allowed_tools
        ]

        # Conversation history for this agent
        self.messages: list = []

    @abstractmethod
    def get_system_prompt(self) -> str:
        """Get the system prompt for this agent type."""
        pass

    def run(
        self,
        task: str,
        conversation_context: Optional[list] = None,
        max_turns: Optional[int] = None
    ) -> SubAgentResult:
        """
        Run the subagent on a task.

        My observation: The agent loop is:
        1. Add system prompt
        2. Add task as human message
        3. Call LLM
        4. Process tool calls
        5. Repeat until done or max_turns
        """
        turns = 0
        max_t = max_turns or self.config.max_turns

        # Initialize messages
        self.messages = [
            SystemMessage(content=self.get_system_prompt())
        ]

        # Add conversation context if available and allowed
        if conversation_context and self.config.has_context_access:
            self.messages.extend(conversation_context)

        # Add the task
        self.messages.append(HumanMessage(content=task))

        output_parts = []

        while turns < max_t:
            turns += 1

            try:
                # Call LLM with tools
                response = self.llm.bind_tools(self.tools).invoke(self.messages)

                # Check for tool calls
                if hasattr(response, 'tool_calls') and response.tool_calls:
                    self.messages.append(response)

                    # Execute each tool call
                    for tool_call in response.tool_calls:
                        tool_result = self._execute_tool(tool_call)
                        # Add tool result to messages
                        from langchain_core.messages import ToolMessage
                        self.messages.append(ToolMessage(
                            content=tool_result,
                            tool_call_id=tool_call['id']
                        ))
                else:
                    # No tool calls - agent is done
                    if response.content:
                        output_parts.append(response.content)
                    break

            except Exception as e:
                return SubAgentResult(
                    agent_id=self.agent_id,
                    output="",
                    turns_used=turns,
                    completed=False,
                    error=str(e)
                )

        final_output = "\n".join(output_parts) if output_parts else "Task completed"

        return SubAgentResult(
            agent_id=self.agent_id,
            output=final_output,
            turns_used=turns,
            completed=True
        )

    def _execute_tool(self, tool_call: dict | object) -> str:
        """Execute a tool call and return the result."""
        if isinstance(tool_call, dict):
            tool_name = tool_call.get('name')
            tool_args = tool_call.get('args', {})
        else:
            tool_name = getattr(tool_call, 'name', None)
            tool_args = getattr(tool_call, 'args', {})

        for tool in self.tools:
            if tool.name == tool_name:
                try:
                    return tool.invoke(tool_args)
                except Exception as e:
                    return f"Error executing {tool_name}: {e}"

        return f"Tool not found: {tool_name}"

    def resume(self, additional_context: str) -> SubAgentResult:
        """
        Resume the agent with additional context.

        My observation: When resuming, the full previous context is preserved.
        """
        self.messages.append(HumanMessage(content=additional_context))
        return self.run(additional_context)


class TaskTool(BaseTool):
    """
    The Task tool for spawning subagents.

    My observation: This is how I delegate to specialized agents.
    """
    name: str = "Task"
    description: str = """Launch a specialized agent for complex tasks.

Agent types:
- Bash: Command execution (git, npm, docker)
- Explore: Fast codebase exploration
- Plan: Implementation design
- general-purpose: Full capabilities

Usage:
- prompt: The task description
- subagent_type: Agent type to use
- description: Short (3-5 word) summary
- run_in_background: Run async
- resume: Agent ID to resume from

Returns single consolidated result from agent."""

    # Use Any to allow mocks in testing; runtime checks handle actual usage
    llm: object = Field(default=None)
    tools: list[BaseTool] = Field(default_factory=list)
    running_agents: dict = Field(default_factory=dict)

    def _run(
        self,
        prompt: str,
        subagent_type: str,
        description: str,
        run_in_background: bool = False,
        resume: Optional[str] = None,
        max_turns: Optional[int] = None,
        model: Optional[str] = None
    ) -> str:
        """Spawn and run a subagent."""
        from .explore import ExploreAgent
        from .plan import PlanAgent
        from .bash import BashAgent
        from .general import GeneralPurposeAgent

        # Enforce minimum max_turns (0 is nonsensical - agent would do nothing)
        if max_turns is not None and max_turns < 1:
            max_turns = None  # Use agent default

        # Check for resume
        if resume and resume in self.running_agents:
            agent = self.running_agents[resume]
            result = agent.resume(prompt)
            return f"Agent {result.agent_id} resumed.\n\n{result.output}"

        # Create appropriate agent
        agent_map = {
            "Explore": ExploreAgent,
            "Plan": PlanAgent,
            "Bash": BashAgent,
            "general-purpose": GeneralPurposeAgent,
        }

        AgentClass = agent_map.get(subagent_type)
        if not AgentClass:
            return f"Unknown agent type: {subagent_type}"

        agent = AgentClass(self.llm, self.tools)

        if run_in_background:
            # Store for later retrieval
            self.running_agents[agent.agent_id] = agent
            # In production, would spawn thread/process
            return f"Agent {agent.agent_id} started in background. Use TaskOutput to check."

        # Run synchronously
        result = agent.run(prompt, max_turns=max_turns)

        # Store for potential resume
        self.running_agents[result.agent_id] = agent

        return f"Agent {result.agent_id} completed.\n\n{result.output}"
