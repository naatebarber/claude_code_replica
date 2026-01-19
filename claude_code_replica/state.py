"""
State Management for Claude Code Replica

This module captures how I (Claude Code) manage internal state:
- Todo list for task tracking and visibility
- Plan mode for read-only constraint enforcement
- Conversation context for long interactions

My observation: I maintain state across turns but tools mutate it.
The state is not just data - it affects my behavior (plan mode restricts tools).
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class TodoStatus(str, Enum):
    """
    I observe three states for todos:
    - pending: not started
    - in_progress: actively working (I try to have only ONE at a time)
    - completed: finished
    """
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class TodoItem(BaseModel):
    """
    A single todo item.

    My observation: I require both content (what to do) and activeForm
    (what I'm currently doing) - the active form is displayed during execution.
    """
    content: str = Field(description="Imperative form: 'Run tests'")
    active_form: str = Field(description="Present continuous: 'Running tests'")
    status: TodoStatus = TodoStatus.PENDING


class TodoList(BaseModel):
    """
    My task tracking system.

    Key behaviors I observe in myself:
    1. I create todos proactively for multi-step tasks
    2. I mark todos complete IMMEDIATELY after finishing (no batching)
    3. I keep exactly ONE todo in_progress at a time
    4. I use todos for planning complex work
    """
    items: list[TodoItem] = Field(default_factory=list)

    def add(self, content: str, active_form: str) -> None:
        self.items.append(TodoItem(
            content=content,
            active_form=active_form,
            status=TodoStatus.PENDING
        ))

    def mark_in_progress(self, index: int) -> None:
        if 0 <= index < len(self.items):
            self.items[index].status = TodoStatus.IN_PROGRESS

    def mark_completed(self, index: int) -> None:
        if 0 <= index < len(self.items):
            self.items[index].status = TodoStatus.COMPLETED

    def get_current_task(self) -> Optional[TodoItem]:
        """Get the currently in-progress task."""
        for item in self.items:
            if item.status == TodoStatus.IN_PROGRESS:
                return item
        return None

    def get_pending(self) -> list[TodoItem]:
        return [item for item in self.items if item.status == TodoStatus.PENDING]

    def replace_all(self, new_items: list[TodoItem]) -> None:
        """Replace entire todo list - this is how TodoWrite works."""
        self.items = new_items

    def add_single(self, content: str, active_form: str) -> int:
        """Add one todo, return its index."""
        self.items.append(TodoItem(
            content=content,
            active_form=active_form,
            status=TodoStatus.PENDING
        ))
        return len(self.items) - 1

    def complete_by_index(self, index: int) -> bool:
        """Mark item complete by index."""
        if 0 <= index < len(self.items):
            self.items[index].status = TodoStatus.COMPLETED
            return True
        return False

    def start_by_index(self, index: int) -> bool:
        """Mark item in_progress (and demote any current in_progress to pending)."""
        if 0 <= index < len(self.items):
            for item in self.items:
                if item.status == TodoStatus.IN_PROGRESS:
                    item.status = TodoStatus.PENDING
            self.items[index].status = TodoStatus.IN_PROGRESS
            return True
        return False

    def remove_by_index(self, index: int) -> bool:
        """Remove item by index."""
        if 0 <= index < len(self.items):
            self.items.pop(index)
            return True
        return False


class PlanMode(BaseModel):
    """
    Plan mode state.

    My observation: When plan mode is active:
    1. I can ONLY read files, not write (except the plan file)
    2. I cannot run destructive bash commands
    3. I must write my plan to a specific file
    4. I exit via ExitPlanMode tool
    """
    active: bool = False
    plan_file_path: Optional[str] = None

    def enter(self, plan_file_path: str) -> None:
        self.active = True
        self.plan_file_path = plan_file_path

    def exit(self) -> None:
        self.active = False
        self.plan_file_path = None

    def can_write_file(self, file_path: str) -> bool:
        """Only the plan file can be written in plan mode."""
        if not self.active:
            return True
        return file_path == self.plan_file_path


@dataclass
class AgentState:
    """
    Complete agent state.

    My observation: This is the mutable context I carry across turns.
    Tools can read and modify this state. The state affects which
    tools I can use and how I behave.
    """
    todos: TodoList = field(default_factory=TodoList)
    plan_mode: PlanMode = field(default_factory=PlanMode)
    working_directory: str = "."

    # Background tasks I've spawned
    background_tasks: dict[str, dict] = field(default_factory=dict)

    # Conversation context for summarization
    message_count: int = 0

    def is_read_only(self) -> bool:
        """Check if we're in a read-only mode."""
        return self.plan_mode.active


class SubAgentType(str, Enum):
    """
    The specialized agent types I can spawn.

    My observation: Each agent type has different tools and purposes:
    - Bash: Command execution specialist
    - Explore: Fast codebase exploration (read-only)
    - Plan: Architectural design
    - general-purpose: Full capabilities
    """
    BASH = "Bash"
    EXPLORE = "Explore"
    PLAN = "Plan"
    GENERAL_PURPOSE = "general-purpose"
    CLAUDE_CODE_GUIDE = "claude-code-guide"
