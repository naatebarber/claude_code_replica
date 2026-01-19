# Tools Subsystem - Engineering Notes

## Tool Index

| Tool | File | Dependencies | Purpose |
|------|------|--------------|---------|
| ReadTool | file_tools.py | none | Read files with line numbers |
| WriteTool | file_tools.py | ReadTool | Create/overwrite files |
| EditTool | file_tools.py | ReadTool | String replacement edits |
| GlobTool | file_tools.py | none | Pattern-based file search |
| GrepTool | file_tools.py | none | Content search (ripgrep/regex) |
| BashTool | bash_tool.py | none | Shell command execution |
| TaskOutputTool | bash_tool.py | BashTool | Get background task output |
| KillShellTool | bash_tool.py | BashTool | Kill background tasks |
| TodoWriteTool | planning_tools.py | AgentState | Manage todo list (replace-all or incremental) |
| EnterPlanModeTool | planning_tools.py | AgentState | Activate plan mode |
| ExitPlanModeTool | planning_tools.py | AgentState | Exit plan mode |
| AskUserQuestionTool | planning_tools.py | none | Collect user input |
| WebFetchTool | web_tools.py | none | Fetch URL content |
| WebSearchTool | web_tools.py | none | Web search |

## file_tools.py

### ReadTool
```python
class ReadTool(BaseTool):
    files_read: set = set()  # Tracks ALL files read this session

    # Args: file_path (absolute), offset?, limit?
    # Returns: "line_num→ content" format
```
**Important:** `files_read` is checked by Write/Edit to enforce read-before-write.

### WriteTool
```python
class WriteTool(BaseTool):
    read_tool: ReadTool  # REQUIRED - passed at init

    def _run(self, file_path, content):
        # If file exists AND not in read_tool.files_read: ERROR
        # Otherwise: write file
```

### EditTool
```python
class EditTool(BaseTool):
    read_tool: ReadTool  # REQUIRED

    # Args: file_path, old_string, new_string, replace_all=False
    # Errors if:
    #   - file not in read_tool.files_read
    #   - old_string not found
    #   - old_string not unique (unless replace_all=True)
```

### GlobTool
```python
# Args: pattern (e.g. "**/*.py"), path?
# Returns: file paths sorted by mtime (most recent first)
# Uses: pathlib.Path.glob()
```

### GrepTool
```python
# Args: pattern (regex), path?, glob?, type?, output_mode, -A/-B/-C, etc.
# output_mode: "content" | "files_with_matches" | "count"
#
# Implementation:
#   1. Try ripgrep (rg) subprocess
#   2. Fallback to Python re module
```

## bash_tool.py

### BashTool
```python
class BashTool(BaseTool):
    background_tasks: dict = {}  # {task_id: subprocess/output}
    sandbox_enabled: bool
    working_directory: str

    # Args: command, description?, timeout?, run_in_background?
```

**Git Safety** (`_check_git_safety`):
Blocks commands matching patterns:
- `git config` (any modification)
- `git push --force` or `-f` to main/master
- `git reset --hard`
- `git rebase -i` (interactive)
- `git add -i` (interactive)

**Sandbox Mode** blocks:
- `rm -rf /`
- `sudo`
- Various destructive patterns

### TaskOutputTool
```python
# Args: task_id, block=True, timeout=30000
# Retrieves output from BashTool.background_tasks[task_id]
```

### KillShellTool
```python
# Args: shell_id
# Terminates background process from BashTool.background_tasks
```

## planning_tools.py

### TodoWriteTool
```python
class TodoWriteTool(BaseTool):
    agent_state: AgentState  # REQUIRED

    # Two modes:
    # 1. Replace-all: todos (list of {content, status, activeForm})
    # 2. Incremental: add, complete, start, remove parameters
    #
    # Examples:
    #   TodoWrite(todos=[...])  # Replace entire list
    #   TodoWrite(add={"content": "Task", "activeForm": "Doing task"})
    #   TodoWrite(complete=0, start=1)  # Complete #0, start #1
    #   TodoWrite(remove=2)  # Remove by index
    #
    # Validates: only one in_progress
```

### EnterPlanModeTool
```python
# Args: none
# Sets: agent_state.plan_mode.active = True
# Generates: plan_file_path based on working directory
```

### ExitPlanModeTool
```python
# Args: allowedPrompts?, pushToRemote?, etc.
# Sets: agent_state.plan_mode.active = False
# Returns: message about plan approval
```

### AskUserQuestionTool
```python
# Args: questions (list of question objects with options)
# Returns: formatted question for user
# Note: User response comes back as next human message
```

## web_tools.py

### WebFetchTool
```python
# Args: url, prompt
# Implementation:
#   1. Fetch URL with requests
#   2. Convert HTML to markdown (html2text)
#   3. Cache result (15 min TTL)
#   4. Return processed content
```

### WebSearchTool
```python
# Args: query, allowed_domains?, blocked_domains?
# Implementation varies - may use search API
```

## Adding a New Tool

1. **Create tool class:**
```python
from langchain_core.tools import BaseTool
from pydantic import Field

class MyTool(BaseTool):
    name: str = "MyTool"
    description: str = "What it does..."

    # Optional dependencies
    some_dependency: SomeClass = Field(exclude=True)

    def _run(self, arg1: str, arg2: int = 10) -> str:
        # Implementation
        return "result"
```

2. **Register in agent.py:**
```python
def _init_tools(self):
    # ... existing tools ...
    self.my_tool = MyTool(some_dependency=self.other_tool)
    self.all_tools.append(self.my_tool)
```

3. **Add to plan mode whitelist if read-only** (agent.py:183-186):
```python
read_only_tools = [
    "Read", "Glob", "Grep", ..., "MyTool"  # if read-only
]
```

## Common Pitfalls

1. **Forgetting to wire dependencies** - Tool works in isolation but fails in agent
2. **Not updating files_read** - Write/Edit will reject valid operations
3. **Assuming relative paths work** - All file tools require absolute paths
4. **Git safety bypass** - Commands are pattern-matched, edge cases may slip through
5. **TodoWrite mode confusion** - Use `todos` param for replace-all, use `add/complete/start/remove` for incremental

## Efficient Tool Usage

### Tool Selection Matrix

| Goal | Best Tool | Why |
|------|-----------|-----|
| Find file by name/pattern | GlobTool | Fastest, no content scanning |
| Find files containing text | GrepTool (files_with_matches) | Returns paths only |
| Find text with context | GrepTool (content, -C flag) | Shows surrounding lines |
| Read known file | ReadTool | Direct access |
| Modify existing file | EditTool (after Read) | Precise string replacement |
| Create new file | WriteTool | Only if file doesn't exist |
| Run shell command | BashTool | For git, npm, tests, etc. |

### Avoiding Redundant Operations

**Skip the Read if:**
- You only need to know IF a file exists (use Glob)
- You only need to know IF text appears somewhere (use Grep with count mode)
- You're searching across many files (use Grep, not sequential Reads)

**Batch operations:**
- Multiple independent reads → call Read tools in parallel
- Multiple greps with different patterns → call Grep tools in parallel
- File + its test file → read both in parallel

**Don't re-read unchanged files:**
- ReadTool.files_read tracks what's been read
- If file hasn't been modified since last read, use cached knowledge
- Exception: If you need exact current line numbers for Edit
