"""Tests for bash execution tools - consolidated."""

import pytest


class TestBashToolSafety:
    """Tests for BashTool safety constraints - consolidated."""

    @pytest.mark.parametrize("command,blocked_reason", [
        ("git config --global user.name test", "config"),
        ("git config user.email test@test.com", "config"),
        ("git push --force origin main", "force"),
        ("git push -f origin main", "force"),
        ("git reset --hard HEAD~1", "reset"),
        ("git commit --no-verify -m 'msg'", "hook"),
        ("git rebase -i HEAD~3", "interactive"),
        ("git add -i", "interactive"),
    ])
    def test_blocks_dangerous_git_commands(self, bash_tool, command, blocked_reason):
        """Test that dangerous git commands are blocked."""
        result = bash_tool.invoke({"command": command})
        assert "Refusing" in result or "Error" in result


class TestBashToolExecution:
    """Tests for BashTool command execution."""

    def test_simple_command_and_exit_code(self, bash_tool):
        """Test command execution and exit code handling."""
        # Success
        result = bash_tool.invoke({"command": "echo 'hello world'"})
        assert "hello world" in result

        # Failure
        result = bash_tool.invoke({"command": "exit 1"})
        assert "exit" in result.lower() or "code" in result.lower()

    def test_working_directory(self, bash_tool, temp_dir):
        """Test that commands run in correct directory."""
        result = bash_tool.invoke({"command": "pwd"})
        assert str(temp_dir) in result

    def test_safe_git_commands_allowed(self, bash_tool):
        """Test that safe git commands are not blocked."""
        result = bash_tool.invoke({"command": "git status 2>&1 || echo 'not a repo'"})
        assert "Refusing" not in result


class TestBashToolBackground:
    """Tests for background command execution."""

    def test_background_command(self, bash_tool):
        """Test that background commands return task info."""
        result = bash_tool.invoke({
            "command": "sleep 0.1 && echo done",
            "run_in_background": True,
        })
        assert "task" in result.lower() or "background" in result.lower()


class TestBashToolTimeout:
    """Tests for command timeout."""

    def test_timeout_enforced(self, bash_tool):
        """Test that commands time out."""
        result = bash_tool.invoke({
            "command": "sleep 5",
            "timeout": 100,
        })
        assert "timeout" in result.lower() or "timed out" in result.lower()


class TestTaskOutputTool:
    """Tests for TaskOutputTool."""

    def test_unknown_task_error(self, bash_tool):
        """Test error handling for unknown task."""
        from claude_code_replica.tools.bash_tool import TaskOutputTool
        task_output = TaskOutputTool(bash_tool=bash_tool)
        result = task_output.invoke({"task_id": "nonexistent", "block": False, "timeout": 1000})
        assert "Error" in result or "not found" in result.lower()


class TestKillShellTool:
    """Tests for KillShellTool."""

    def test_unknown_task_error(self, bash_tool):
        """Test error handling for unknown shell."""
        from claude_code_replica.tools.bash_tool import KillShellTool
        kill_tool = KillShellTool(bash_tool=bash_tool)
        result = kill_tool.invoke({"shell_id": "nonexistent"})
        assert "Error" in result or "not found" in result.lower()
