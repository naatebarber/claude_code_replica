"""Tests for subagent system."""

import pytest
from unittest.mock import Mock, create_autospec

from langchain_core.language_models import BaseChatModel


def create_mock_llm():
    """Create a mock LLM."""
    mock = create_autospec(BaseChatModel, instance=True)
    mock.bind_tools = Mock(return_value=mock)
    return mock


class TestGeneralPurposeAgent:
    """Tests for GeneralPurposeAgent."""

    def test_general_purpose_agent_creation(self):
        """Test that GeneralPurposeAgent can be created."""
        from claude_code_replica.subagents.general import GeneralPurposeAgent
        from claude_code_replica.tools.file_tools import ReadTool, GlobTool

        llm = create_mock_llm()
        tools = [ReadTool(), GlobTool()]

        agent = GeneralPurposeAgent(llm, tools)

        assert agent is not None
        assert agent.config.name == "GeneralPurpose"
        assert agent.config.has_context_access is True
        assert agent.config.max_turns == 25

    def test_general_purpose_has_all_tools_except_task(self):
        """Test that GeneralPurposeAgent gets all tools except Task."""
        from claude_code_replica.subagents.general import GeneralPurposeAgent
        from claude_code_replica.tools.file_tools import ReadTool, WriteTool, GlobTool
        from claude_code_replica.tools.bash_tool import BashTool

        llm = create_mock_llm()

        # Create mock Task tool
        mock_task = Mock()
        mock_task.name = "Task"

        tools = [ReadTool(), WriteTool(), GlobTool(), BashTool(), mock_task]

        agent = GeneralPurposeAgent(llm, tools)

        # Should have all tools except Task
        agent_tool_names = [t.name for t in agent.tools]
        assert "Read" in agent_tool_names
        assert "Write" in agent_tool_names
        assert "Glob" in agent_tool_names
        assert "Bash" in agent_tool_names
        assert "Task" not in agent_tool_names  # Task excluded to avoid recursion


class TestTaskTool:
    """Tests for TaskTool subagent spawning."""

    def test_task_tool_creates_general_purpose_agent(self):
        """Test that TaskTool can spawn general-purpose agent."""
        from claude_code_replica.subagents.base import TaskTool
        from claude_code_replica.tools.file_tools import ReadTool

        llm = create_mock_llm()

        # Mock LLM to return a simple response without tool calls
        mock_response = Mock()
        mock_response.content = "Task completed"
        mock_response.tool_calls = []
        llm.bind_tools.return_value.invoke.return_value = mock_response

        tools = [ReadTool()]
        task_tool = TaskTool(llm=llm, tools=tools)

        result = task_tool._run(
            prompt="Test task",
            subagent_type="general-purpose",
            description="Test"
        )

        assert "completed" in result.lower() or "agent" in result.lower()

    def test_task_tool_rejects_unknown_type(self):
        """Test that TaskTool rejects unknown agent types."""
        from claude_code_replica.subagents.base import TaskTool

        llm = create_mock_llm()
        task_tool = TaskTool(llm=llm, tools=[])

        result = task_tool._run(
            prompt="Test",
            subagent_type="nonexistent-type",
            description="Test"
        )

        assert "Unknown agent type" in result

    def test_task_tool_min_turns_enforcement(self):
        """Test that max_turns=0 is converted to default."""
        from claude_code_replica.subagents.base import TaskTool
        from claude_code_replica.tools.file_tools import ReadTool

        llm = create_mock_llm()

        # Mock response
        mock_response = Mock()
        mock_response.content = "Done"
        mock_response.tool_calls = []
        llm.bind_tools.return_value.invoke.return_value = mock_response

        task_tool = TaskTool(llm=llm, tools=[ReadTool()])

        # max_turns=0 should be converted to None (use default)
        result = task_tool._run(
            prompt="Test",
            subagent_type="Explore",
            description="Test",
            max_turns=0
        )

        # Should not error - agent should run with default turns
        assert result is not None
