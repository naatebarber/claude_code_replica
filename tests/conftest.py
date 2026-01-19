"""Pytest fixtures for Claude Code Replica tests."""

import os
import tempfile
import pytest
from pathlib import Path

from claude_code_replica.state import AgentState, TodoList, PlanMode
from claude_code_replica.tools.file_tools import ReadTool, WriteTool, EditTool, GlobTool, GrepTool
from claude_code_replica.tools.bash_tool import BashTool, TaskOutputTool, KillShellTool
from claude_code_replica.tools.planning_tools import (
    TodoWriteTool,
    EnterPlanModeTool,
    ExitPlanModeTool,
)


@pytest.fixture
def temp_dir():
    """Create a temporary directory for file operations."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_file(temp_dir):
    """Create a sample file for testing."""
    file_path = temp_dir / "sample.txt"
    file_path.write_text("line 1\nline 2\nline 3\n")
    return file_path


@pytest.fixture
def sample_python_file(temp_dir):
    """Create a sample Python file for testing."""
    file_path = temp_dir / "sample.py"
    file_path.write_text('''def hello():
    """Say hello."""
    print("Hello, world!")

def goodbye():
    """Say goodbye."""
    print("Goodbye, world!")
''')
    return file_path


@pytest.fixture
def nested_files(temp_dir):
    """Create nested directory structure with files."""
    (temp_dir / "src").mkdir()
    (temp_dir / "src" / "utils").mkdir()

    (temp_dir / "main.py").write_text("# main file")
    (temp_dir / "src" / "app.py").write_text("# app file")
    (temp_dir / "src" / "utils" / "helpers.py").write_text("# helpers file")
    (temp_dir / "README.md").write_text("# README")

    return temp_dir


@pytest.fixture
def agent_state():
    """Create a fresh AgentState."""
    return AgentState()


@pytest.fixture
def read_tool():
    """Create a ReadTool instance."""
    return ReadTool()


@pytest.fixture
def write_tool(read_tool):
    """Create a WriteTool linked to ReadTool."""
    return WriteTool(read_tool=read_tool)


@pytest.fixture
def edit_tool(read_tool):
    """Create an EditTool linked to ReadTool."""
    return EditTool(read_tool=read_tool)


@pytest.fixture
def glob_tool():
    """Create a GlobTool instance."""
    return GlobTool()


@pytest.fixture
def grep_tool():
    """Create a GrepTool instance."""
    return GrepTool()


@pytest.fixture
def bash_tool(temp_dir):
    """Create a BashTool with sandbox enabled."""
    return BashTool(sandbox_enabled=True, working_directory=str(temp_dir))


@pytest.fixture
def bash_tool_no_sandbox(temp_dir):
    """Create a BashTool with sandbox disabled."""
    return BashTool(sandbox_enabled=False, working_directory=str(temp_dir))


@pytest.fixture
def todo_tool(agent_state):
    """Create a TodoWriteTool linked to AgentState."""
    return TodoWriteTool(agent_state=agent_state)


@pytest.fixture
def enter_plan_tool(agent_state):
    """Create an EnterPlanModeTool linked to AgentState."""
    return EnterPlanModeTool(agent_state=agent_state)


@pytest.fixture
def exit_plan_tool(agent_state):
    """Create an ExitPlanModeTool linked to AgentState."""
    return ExitPlanModeTool(agent_state=agent_state)


