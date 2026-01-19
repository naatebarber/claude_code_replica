"""Tests for agent initialization and configuration - consolidated."""

import pytest
from unittest.mock import Mock, create_autospec

from langchain_core.language_models import BaseChatModel
from claude_code_replica.agent import ClaudeCodeAgent, AgentConfig, TOOLS_REQUIRING_APPROVAL


def create_mock_llm():
    """Create a mock LLM that passes pydantic validation."""
    mock = create_autospec(BaseChatModel, instance=True)
    mock.bind_tools = Mock(return_value=mock)
    return mock


class TestAgentConfig:
    """Tests for AgentConfig."""

    def test_config_values(self):
        """Test default and custom config values."""
        # Defaults
        default = AgentConfig()
        assert default.working_directory == "."
        assert default.sandbox_enabled is True
        assert default.max_turns_per_message == 50

        # Custom
        custom = AgentConfig(
            working_directory="/custom",
            sandbox_enabled=False,
            max_turns_per_message=10,
        )
        assert custom.working_directory == "/custom"
        assert custom.sandbox_enabled is False


class TestClaudeCodeAgent:
    """Tests for ClaudeCodeAgent initialization and tools."""

    @pytest.fixture
    def mock_llm(self):
        return create_mock_llm()

    def test_agent_initialization_and_tools(self, mock_llm):
        """Test agent initializes with all required tools properly linked."""
        agent = ClaudeCodeAgent(llm=mock_llm)

        # Basic init
        assert agent.llm == mock_llm
        assert agent.config is not None
        assert agent.state is not None
        assert len(agent.messages) == 0

        # All tools present
        tool_names = [t.name for t in agent.all_tools]
        expected = [
            "Read", "Write", "Edit", "Glob", "Grep",
            "Bash", "TaskOutput", "KillShell",
            "TodoWrite", "EnterPlanMode", "ExitPlanMode",
            "WebFetch", "WebSearch", "Task",
        ]
        for name in expected:
            assert name in tool_names, f"Missing tool: {name}"

        # Tool linking
        assert agent.write_tool.read_tool is agent.read_tool
        assert agent.edit_tool.read_tool is agent.read_tool
        assert agent.todo_tool.agent_state is agent.state

    def test_state_management(self, mock_llm):
        """Test agent state management: todos, reset, plan mode."""
        agent = ClaudeCodeAgent(llm=mock_llm)

        # Initial state
        assert len(agent.state.todos.items) == 0
        assert agent.state.plan_mode.active is False

        # Modify state
        agent.state.todos.add("Task", "Doing task")
        agent.state.plan_mode.enter("/plan.md")
        agent.messages.append({"role": "user", "content": "test"})

        # Reset clears all
        agent.reset()
        assert len(agent.state.todos.items) == 0
        assert agent.state.plan_mode.active is False
        assert len(agent.messages) == 0

    def test_plan_mode_tool_filtering(self, mock_llm):
        """Test that plan mode restricts available tools."""
        agent = ClaudeCodeAgent(llm=mock_llm)

        # Normal mode - all tools
        tools = agent._get_available_tools()
        tool_names = [t.name for t in tools]
        assert "Write" in tool_names
        assert "Edit" in tool_names
        assert "Bash" in tool_names

        # Plan mode - read-only tools
        agent.state.plan_mode.enter("/plan.md")
        tools = agent._get_available_tools()
        tool_names = [t.name for t in tools]
        assert "Read" in tool_names
        assert "Glob" in tool_names
        assert "ExitPlanMode" in tool_names
        assert "Write" not in tool_names
        assert "Edit" not in tool_names

    def test_system_prompt_dynamic(self, mock_llm):
        """Test that system prompt includes state-dependent info."""
        config = AgentConfig(working_directory="/test/dir")
        agent = ClaudeCodeAgent(llm=mock_llm, config=config)

        prompt = agent._build_system_prompt()
        assert "/test/dir" in prompt

        # Plan mode adds info
        agent.state.plan_mode.enter("/my/plan.md")
        prompt = agent._build_system_prompt()
        assert "/my/plan.md" in prompt

    def test_todo_summary(self, mock_llm):
        """Test todo summary generation."""
        agent = ClaudeCodeAgent(llm=mock_llm)

        # Empty
        assert "No todos" in agent.get_todo_summary()

        # With items
        agent.state.todos.add("Task 1", "Doing Task 1")
        agent.state.todos.add("Task 2", "Doing Task 2")
        summary = agent.get_todo_summary()
        assert "Task 1" in summary
        assert "Task 2" in summary


class TestToolApproval:
    """Tests for tool approval flow."""

    @pytest.fixture
    def mock_llm(self):
        return create_mock_llm()

    def test_tools_requiring_approval(self):
        """Test that the right tools require approval."""
        assert "Edit" in TOOLS_REQUIRING_APPROVAL
        assert "Write" in TOOLS_REQUIRING_APPROVAL
        assert "Bash" in TOOLS_REQUIRING_APPROVAL
        assert "Read" not in TOOLS_REQUIRING_APPROVAL
        assert "Glob" not in TOOLS_REQUIRING_APPROVAL

    def test_approval_callback_rejects(self, mock_llm):
        """Test that rejected tools return rejection message."""
        agent = ClaudeCodeAgent(llm=mock_llm)

        # Set approval callback that always rejects
        agent.on_tool_approval = lambda name, args: False

        # Simulate tool call
        tool_calls = [{"name": "Bash", "args": {"command": "ls"}, "id": "1"}]
        results = agent._execute_tool_calls(tool_calls)

        assert len(results) == 1
        assert "rejected" in results[0].lower()

    def test_approval_callback_approves(self, mock_llm):
        """Test that approved tools execute normally."""
        agent = ClaudeCodeAgent(llm=mock_llm)

        # Set approval callback that always approves
        agent.on_tool_approval = lambda name, args: True

        # Test Bash with approval - should execute and return output
        tool_calls = [{
            "name": "Bash",
            "args": {"command": "echo hello"},
            "id": "1"
        }]
        results = agent._execute_tool_calls(tool_calls)

        assert len(results) == 1
        assert "rejected" not in results[0].lower()
        assert "hello" in results[0]  # Command actually executed

    def test_no_approval_for_safe_tools(self, mock_llm, tmp_path):
        """Test that safe tools don't trigger approval callback."""
        agent = ClaudeCodeAgent(llm=mock_llm)

        approval_called = []
        agent.on_tool_approval = lambda name, args: approval_called.append(name) or True

        # Test Read tool (should not trigger approval)
        test_file = tmp_path / "test.txt"
        test_file.write_text("content")

        tool_calls = [{"name": "Read", "args": {"file_path": str(test_file)}, "id": "1"}]
        agent._execute_tool_calls(tool_calls)

        assert len(approval_called) == 0  # Approval not called for Read
