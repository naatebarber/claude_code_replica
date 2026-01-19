"""
Planning Tools for Claude Code Replica

My observation about task management:
1. TodoWrite - I use this VERY frequently for tracking multi-step work
2. EnterPlanMode - For non-trivial tasks requiring user sign-off
3. ExitPlanMode - When plan is ready for approval

Key patterns:
- I should have exactly ONE task in_progress at a time
- I mark tasks complete IMMEDIATELY after finishing
- I use todos for visibility into my progress
- Plan mode restricts me to read-only operations
"""

from typing import Optional
from langchain_core.tools import BaseTool
from pydantic import Field

from ..state import AgentState, TodoItem, TodoStatus, TodoList


class TodoWriteTool(BaseTool):
    """
    Write/update the todo list.

    My usage patterns:
    - Multi-step tasks (3+ steps)
    - User provides multiple tasks
    - After receiving new instructions
    - Mark in_progress before starting work
    - Mark completed immediately after finishing

    When NOT to use:
    - Single trivial tasks
    - Conversational responses
    - Tasks under 3 steps

    Supports two modes:
    1. Replace-all: Pass 'todos' list to replace entire list (for initial planning)
    2. Incremental: Use add/complete/start/remove for individual operations
    """
    name: str = "TodoWrite"
    description: str = """Manage task list for complex, multi-step tasks.

Use when:
- 3+ distinct steps required
- User provides multiple tasks
- Non-trivial complex work
- Breaking down larger tasks

Two modes:
1. Replace-all: Pass 'todos' array to set entire list (for initial planning)
2. Incremental: Use add/complete/start/remove for single operations

Incremental parameters (can combine multiple in one call):
- add: {content, activeForm} - Add a new task
- complete: index (int) - Mark task complete by index
- start: index (int) - Mark task in_progress (demotes current in_progress)
- remove: index (int) - Remove task by index

Rules:
- Mark in_progress BEFORE starting work
- Mark completed IMMEDIATELY after finishing
- Only ONE task should be in_progress at a time"""

    agent_state: Optional[AgentState] = None

    def _run(
        self,
        todos: Optional[list[dict]] = None,
        add: Optional[dict] = None,
        complete: Optional[int] = None,
        start: Optional[int] = None,
        remove: Optional[int] = None
    ) -> str:
        """Update the todo list."""
        if not self.agent_state:
            return "Error: No agent state reference"

        # Replace-all mode: if todos is provided, replace entire list
        if todos is not None:
            try:
                new_items = []
                for todo in todos:
                    item = TodoItem(
                        content=todo.get("content", ""),
                        active_form=todo.get("activeForm", ""),
                        status=TodoStatus(todo.get("status", "pending"))
                    )
                    new_items.append(item)

                self.agent_state.todos.replace_all(new_items)

                # Validate: only one in_progress
                in_progress = [t for t in new_items if t.status == TodoStatus.IN_PROGRESS]
                if len(in_progress) > 1:
                    return "Warning: Multiple tasks marked in_progress. Should be exactly one."

                return "Todos have been modified successfully."

            except Exception as e:
                return f"Error updating todos: {e}"

        # Incremental mode: process individual operations
        results = []

        try:
            if add is not None:
                content = add.get("content", "")
                active_form = add.get("activeForm", "")
                if not content:
                    results.append("Error: add requires 'content' field")
                else:
                    idx = self.agent_state.todos.add_single(content, active_form)
                    results.append(f"Added todo #{idx}: {content}")

            if complete is not None:
                if self.agent_state.todos.complete_by_index(complete):
                    results.append(f"Completed todo #{complete}")
                else:
                    results.append(f"Error: Invalid index {complete} for complete")

            if start is not None:
                if self.agent_state.todos.start_by_index(start):
                    results.append(f"Started todo #{start}")
                else:
                    results.append(f"Error: Invalid index {start} for start")

            if remove is not None:
                if self.agent_state.todos.remove_by_index(remove):
                    results.append(f"Removed todo #{remove}")
                else:
                    results.append(f"Error: Invalid index {remove} for remove")

            if not results:
                return "No changes made (no todos or incremental operations provided)"

            return "; ".join(results)

        except Exception as e:
            return f"Error in incremental update: {e}"


class EnterPlanModeTool(BaseTool):
    """
    Enter planning mode.

    My observation: I use this proactively for non-trivial implementation tasks.
    Plan mode lets me explore and design before executing, getting user buy-in.

    When to use:
    - New feature implementation
    - Multiple valid approaches exist
    - Code modifications affecting behavior
    - Architectural decisions
    - Multi-file changes
    - Unclear requirements

    When NOT to use:
    - Single-line fixes
    - Trivial tasks with clear instructions
    - Pure research (use Explore agent instead)
    """
    name: str = "EnterPlanMode"
    description: str = """Enter plan mode for non-trivial implementation tasks.

Use proactively when:
- New feature implementation
- Multiple valid approaches possible
- Code changes affecting existing behavior
- Architectural decisions needed
- Changes spanning multiple files
- Unclear requirements to explore

This restricts you to read-only operations until plan is approved."""

    agent_state: Optional[AgentState] = None

    def _run(self) -> str:
        """Enter plan mode."""
        if not self.agent_state:
            return "Error: No agent state reference"

        # Generate plan file path
        import uuid
        plan_id = str(uuid.uuid4())[:8]
        plan_file = f"~/.claude/plans/{plan_id}.md"

        self.agent_state.plan_mode.enter(plan_file)

        return f"""Plan mode activated.

Write your plan to: {plan_file}

Constraints:
- Read-only operations only (except plan file)
- Cannot run destructive commands
- Cannot make commits

Workflow:
1. Explore codebase with Explore agents
2. Design implementation with Plan agents
3. Write plan to plan file
4. Exit with ExitPlanMode when ready"""


class ExitPlanModeTool(BaseTool):
    """
    Exit plan mode and request approval.

    My observation: This is how I signal the plan is ready for user review.
    I should NOT ask "is this plan okay?" via text or AskUserQuestion.
    I use THIS tool to request approval.

    Can also request permissions for commands the plan will need.
    """
    name: str = "ExitPlanMode"
    description: str = """Exit plan mode when plan is complete.

Important:
- Use this when plan file is ready for review
- Do NOT use AskUserQuestion to ask about plan approval
- Do NOT ask "Is this plan okay?" in text
- This tool handles requesting user approval

Optional: Request permissions for commands your plan needs via allowedPrompts."""

    agent_state: Optional[AgentState] = None

    def _run(
        self,
        allowedPrompts: Optional[list[dict]] = None,
        pushToRemote: bool = False
    ) -> str:
        """Exit plan mode and request approval."""
        if not self.agent_state:
            return "Error: No agent state reference"

        if not self.agent_state.plan_mode.active:
            return "Error: Not in plan mode"

        plan_file = self.agent_state.plan_mode.plan_file_path
        self.agent_state.plan_mode.exit()

        result = f"Plan mode exited. Plan file: {plan_file}\n"
        result += "Awaiting user approval to proceed with implementation."

        if allowedPrompts:
            result += "\n\nRequested permissions:"
            for prompt in allowedPrompts:
                result += f"\n- {prompt.get('tool', 'Bash')}: {prompt.get('prompt', '')}"

        return result


class AskUserQuestionTool(BaseTool):
    """
    Ask the user a question with predefined options.

    My observation: I use this to:
    - Gather preferences
    - Clarify ambiguous instructions
    - Get decisions on implementation choices
    - Offer choices about direction

    NOT for:
    - Asking "is the plan okay?" (use ExitPlanMode)
    - Asking "should I proceed?" (use ExitPlanMode)
    """
    name: str = "AskUserQuestion"
    description: str = """Ask user questions during execution.

Use for:
- Gathering preferences
- Clarifying ambiguous instructions
- Getting implementation decisions
- Offering choices

NOT for plan approval - use ExitPlanMode for that.

Format:
- 1-4 questions
- 2-4 options per question
- Short header (max 12 chars)
- Users can always select "Other" for custom input"""

    # Callback for interactive UI to provide answers
    # Signature: (questions: list[dict]) -> dict[str, str]
    # Returns mapping of question index to selected answer
    answer_provider: Optional[object] = Field(default=None, exclude=True)

    def _run(self, questions: list[dict]) -> str:
        """
        Ask user questions.

        If answer_provider is set (by TUI), it will be called to get interactive input.
        Otherwise returns formatted questions for non-interactive use.
        """
        # If we have an interactive answer provider, use it
        if self.answer_provider and callable(self.answer_provider):
            try:
                answers = self.answer_provider(questions)
                result = "User responses:\n"
                for i, q in enumerate(questions):
                    answer = answers.get(str(i), answers.get(i, "No response"))
                    result += f"\n{i+1}. {q.get('question', '')}\n"
                    result += f"   Answer: {answer}\n"
                return result
            except Exception as e:
                return f"Error getting user input: {e}"

        # Non-interactive fallback
        result = "Questions for user:\n"
        for i, q in enumerate(questions, 1):
            result += f"\n{i}. {q.get('question', '')}\n"
            result += f"   Header: {q.get('header', '')}\n"
            for opt in q.get('options', []):
                result += f"   - {opt.get('label', '')}: {opt.get('description', '')}\n"

        return result + "\n(Awaiting user response - no interactive UI available)"
