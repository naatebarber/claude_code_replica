"""Tests for planning and task management tools - consolidated."""

import pytest
from claude_code_replica.state import TodoStatus


class TestTodoWriteTool:
    """Tests for TodoWriteTool."""

    def test_todo_lifecycle(self, todo_tool, agent_state):
        """Test adding, updating, and replacing todos."""
        # Add todos
        result = todo_tool.invoke({
            "todos": [
                {"content": "Task 1", "activeForm": "Doing Task 1", "status": "pending"},
                {"content": "Task 2", "activeForm": "Doing Task 2", "status": "pending"},
            ]
        })
        assert "success" in result.lower()
        assert len(agent_state.todos.items) == 2

        # Update status
        result = todo_tool.invoke({
            "todos": [
                {"content": "Task 1", "activeForm": "Doing Task 1", "status": "in_progress"},
                {"content": "Task 2", "activeForm": "Doing Task 2", "status": "completed"},
            ]
        })
        assert agent_state.todos.items[0].status == TodoStatus.IN_PROGRESS
        assert agent_state.todos.items[1].status == TodoStatus.COMPLETED

    def test_warns_multiple_in_progress(self, todo_tool, agent_state):
        """Test warning when multiple tasks are in_progress."""
        result = todo_tool.invoke({
            "todos": [
                {"content": "Task 1", "activeForm": "Doing 1", "status": "in_progress"},
                {"content": "Task 2", "activeForm": "Doing 2", "status": "in_progress"},
            ]
        })
        assert "warning" in result.lower() or "multiple" in result.lower()

    def test_no_state_error(self):
        """Test error when no state is configured."""
        from claude_code_replica.tools.planning_tools import TodoWriteTool
        tool = TodoWriteTool(agent_state=None)
        result = tool.invoke({"todos": []})
        assert "Error" in result


class TestTodoWriteIncremental:
    """Tests for TodoWriteTool incremental operations."""

    def test_incremental_add(self, todo_tool, agent_state):
        """Test adding a single todo."""
        result = todo_tool.invoke({
            "add": {"content": "New task", "activeForm": "Working on new task"}
        })
        assert "Added todo #0" in result
        assert len(agent_state.todos.items) == 1
        assert agent_state.todos.items[0].content == "New task"
        assert agent_state.todos.items[0].active_form == "Working on new task"
        assert agent_state.todos.items[0].status == TodoStatus.PENDING

    def test_incremental_add_multiple(self, todo_tool, agent_state):
        """Test adding multiple todos incrementally."""
        todo_tool.invoke({"add": {"content": "Task 1", "activeForm": "Doing 1"}})
        todo_tool.invoke({"add": {"content": "Task 2", "activeForm": "Doing 2"}})
        todo_tool.invoke({"add": {"content": "Task 3", "activeForm": "Doing 3"}})

        assert len(agent_state.todos.items) == 3
        assert agent_state.todos.items[0].content == "Task 1"
        assert agent_state.todos.items[2].content == "Task 3"

    def test_incremental_start(self, todo_tool, agent_state):
        """Test starting a task."""
        # Setup: add some tasks
        todo_tool.invoke({"add": {"content": "Task 1", "activeForm": "Doing 1"}})
        todo_tool.invoke({"add": {"content": "Task 2", "activeForm": "Doing 2"}})

        # Start first task
        result = todo_tool.invoke({"start": 0})
        assert "Started todo #0" in result
        assert agent_state.todos.items[0].status == TodoStatus.IN_PROGRESS
        assert agent_state.todos.items[1].status == TodoStatus.PENDING

    def test_incremental_start_demotes_previous(self, todo_tool, agent_state):
        """Test that starting a new task demotes the previous in_progress."""
        # Setup
        todo_tool.invoke({"add": {"content": "Task 1", "activeForm": "Doing 1"}})
        todo_tool.invoke({"add": {"content": "Task 2", "activeForm": "Doing 2"}})
        todo_tool.invoke({"start": 0})

        # Start second task - should demote first
        todo_tool.invoke({"start": 1})
        assert agent_state.todos.items[0].status == TodoStatus.PENDING
        assert agent_state.todos.items[1].status == TodoStatus.IN_PROGRESS

    def test_incremental_complete(self, todo_tool, agent_state):
        """Test completing a task."""
        todo_tool.invoke({"add": {"content": "Task 1", "activeForm": "Doing 1"}})
        todo_tool.invoke({"start": 0})

        result = todo_tool.invoke({"complete": 0})
        assert "Completed todo #0" in result
        assert agent_state.todos.items[0].status == TodoStatus.COMPLETED

    def test_incremental_complete_and_start(self, todo_tool, agent_state):
        """Test completing one task and starting the next in one call."""
        todo_tool.invoke({"add": {"content": "Task 1", "activeForm": "Doing 1"}})
        todo_tool.invoke({"add": {"content": "Task 2", "activeForm": "Doing 2"}})
        todo_tool.invoke({"start": 0})

        # Complete first, start second
        result = todo_tool.invoke({"complete": 0, "start": 1})
        assert "Completed todo #0" in result
        assert "Started todo #1" in result
        assert agent_state.todos.items[0].status == TodoStatus.COMPLETED
        assert agent_state.todos.items[1].status == TodoStatus.IN_PROGRESS

    def test_incremental_remove(self, todo_tool, agent_state):
        """Test removing a task."""
        todo_tool.invoke({"add": {"content": "Task 1", "activeForm": "Doing 1"}})
        todo_tool.invoke({"add": {"content": "Task 2", "activeForm": "Doing 2"}})

        result = todo_tool.invoke({"remove": 0})
        assert "Removed todo #0" in result
        assert len(agent_state.todos.items) == 1
        assert agent_state.todos.items[0].content == "Task 2"

    def test_incremental_invalid_index(self, todo_tool, agent_state):
        """Test error handling for invalid indices."""
        result = todo_tool.invoke({"complete": 999})
        assert "Invalid index" in result or "Error" in result

        result = todo_tool.invoke({"start": -1})
        assert "Invalid index" in result or "Error" in result

        result = todo_tool.invoke({"remove": 0})
        assert "Invalid index" in result or "Error" in result

    def test_incremental_add_missing_content(self, todo_tool, agent_state):
        """Test error when add is missing content."""
        result = todo_tool.invoke({"add": {"activeForm": "Doing something"}})
        assert "Error" in result

    def test_no_operations_returns_message(self, todo_tool, agent_state):
        """Test that calling with no parameters returns appropriate message."""
        result = todo_tool.invoke({})
        assert "No changes made" in result

    def test_replace_all_still_works(self, todo_tool, agent_state):
        """Test that replace-all mode still works alongside incremental."""
        # Add some tasks incrementally
        todo_tool.invoke({"add": {"content": "Task 1", "activeForm": "Doing 1"}})
        todo_tool.invoke({"add": {"content": "Task 2", "activeForm": "Doing 2"}})

        # Replace all
        result = todo_tool.invoke({
            "todos": [
                {"content": "New Task A", "activeForm": "Doing A", "status": "pending"},
            ]
        })
        assert "success" in result.lower()
        assert len(agent_state.todos.items) == 1
        assert agent_state.todos.items[0].content == "New Task A"


class TestPlanModeTools:
    """Tests for EnterPlanMode and ExitPlanMode."""

    def test_plan_mode_lifecycle(self, enter_plan_tool, exit_plan_tool, agent_state):
        """Test entering and exiting plan mode."""
        # Enter
        assert agent_state.plan_mode.active is False
        result = enter_plan_tool.invoke({})
        assert agent_state.plan_mode.active is True
        assert agent_state.plan_mode.plan_file_path is not None
        assert ".md" in agent_state.plan_mode.plan_file_path

        # Exit
        result = exit_plan_tool.invoke({})
        assert agent_state.plan_mode.active is False
        assert "approval" in result.lower() or "exit" in result.lower()

    def test_exit_without_enter_fails(self, exit_plan_tool, agent_state):
        """Test that exiting without entering fails."""
        result = exit_plan_tool.invoke({})
        assert "Error" in result or "not in plan mode" in result.lower()

    def test_exit_with_permissions(self, enter_plan_tool, exit_plan_tool, agent_state):
        """Test exit with requested permissions."""
        enter_plan_tool.invoke({})
        result = exit_plan_tool.invoke({
            "allowedPrompts": [
                {"tool": "Bash", "prompt": "run tests"},
            ]
        })
        assert "run tests" in result


