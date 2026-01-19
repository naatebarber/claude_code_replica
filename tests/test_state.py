"""Tests for state management - consolidated."""

import pytest
from claude_code_replica.state import (
    AgentState,
    TodoList,
    TodoItem,
    TodoStatus,
    PlanMode,
    SubAgentType,
)


class TestTodoList:
    """Tests for TodoList - core functionality only."""

    def test_add_and_manage_items(self):
        """Test full lifecycle: add, mark progress, complete."""
        todos = TodoList()
        assert len(todos.items) == 0

        # Add items
        todos.add("Task 1", "Doing Task 1")
        todos.add("Task 2", "Doing Task 2")
        assert len(todos.items) == 2
        assert todos.items[0].status == TodoStatus.PENDING

        # Mark in progress
        todos.mark_in_progress(0)
        assert todos.items[0].status == TodoStatus.IN_PROGRESS
        assert todos.get_current_task().content == "Task 1"

        # Complete
        todos.mark_completed(0)
        assert todos.items[0].status == TodoStatus.COMPLETED

        # Pending count
        assert len(todos.get_pending()) == 1

    def test_replace_all(self):
        """Test replace_all behavior (critical - TodoWrite uses this)."""
        todos = TodoList()
        todos.add("Old task", "Doing old task")

        new_items = [
            TodoItem(content="New 1", active_form="Doing New 1"),
            TodoItem(content="New 2", active_form="Doing New 2"),
        ]
        todos.replace_all(new_items)

        assert len(todos.items) == 2
        assert todos.items[0].content == "New 1"

    def test_invalid_index_safe(self):
        """Test that invalid indices don't crash."""
        todos = TodoList()
        todos.add("Task", "Doing")
        todos.mark_in_progress(999)  # Should not raise
        todos.mark_completed(-1)
        assert todos.items[0].status == TodoStatus.PENDING


class TestPlanMode:
    """Tests for PlanMode - file write restrictions."""

    def test_plan_mode_lifecycle(self):
        """Test enter/exit and file restrictions."""
        plan = PlanMode()
        assert plan.active is False
        assert plan.can_write_file("/any/file.py") is True

        # Enter
        plan.enter("/path/to/plan.md")
        assert plan.active is True
        assert plan.can_write_file("/path/to/plan.md") is True
        assert plan.can_write_file("/other/file.py") is False

        # Exit
        plan.exit()
        assert plan.active is False
        assert plan.can_write_file("/any/file.py") is True


class TestAgentState:
    """Tests for AgentState - composite state."""

    def test_state_initialization_and_read_only(self):
        """Test default state and read-only detection."""
        state = AgentState()
        assert len(state.todos.items) == 0
        assert state.plan_mode.active is False
        assert state.is_read_only() is False

        state.plan_mode.enter("/plan.md")
        assert state.is_read_only() is True


class TestSubAgentType:
    """Test that SubAgentType includes general-purpose."""

    def test_general_purpose_exists(self):
        """Verify general-purpose is a valid subagent type."""
        assert SubAgentType.GENERAL_PURPOSE.value == "general-purpose"
