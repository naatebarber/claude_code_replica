"""
Bash Execution Tool for Claude Code Replica

My critical observations about Bash usage:
1. This is for TERMINAL operations only - NOT file operations
2. Has timeout (default 2 min, max 10 min)
3. Can run in background
4. Has extensive safety constraints for git operations
5. Must quote paths with spaces
6. Prefer specialized tools over bash when possible

Safety constraints I enforce:
- NEVER update git config
- NEVER run destructive git commands without explicit request
- NEVER skip hooks
- NEVER force push to main/master
- NEVER commit without explicit request
"""

import subprocess
import shlex
import os
from typing import Optional
from langchain_core.tools import BaseTool
from pydantic import Field


class BashTool(BaseTool):
    """
    Execute bash commands in a persistent shell session.

    My usage patterns:
    - git operations
    - npm/pip/cargo commands
    - docker commands
    - Running tests and builds

    What I should NOT use this for (use specialized tools instead):
    - Reading files (use Read)
    - Writing files (use Write)
    - Editing files (use Edit)
    - Finding files (use Glob)
    - Searching content (use Grep)
    - Communicating with user (output text directly)
    """
    name: str = "Bash"
    description: str = """Execute bash commands with optional timeout.

IMPORTANT: Use specialized tools instead for file operations:
- Read files: Use Read (NOT cat/head/tail)
- Write files: Use Write (NOT echo/heredoc)
- Edit files: Use Edit (NOT sed/awk)
- Find files: Use Glob (NOT find/ls)
- Search content: Use Grep (NOT grep/rg)

Usage:
- command: The command to execute
- description: Clear description of what command does
- timeout: Max 600000ms (10 min), default 120000ms (2 min)
- run_in_background: Run async and get output later

Safety:
- Always quote paths with spaces
- For git: NEVER update config, force push, skip hooks, or amend
- Commands timeout after 2 minutes by default"""

    # Track background processes
    background_tasks: dict = Field(default_factory=dict)

    # Sandbox mode (blocks destructive commands)
    sandbox_enabled: bool = True

    # Working directory
    working_directory: str = Field(default=".")

    def _is_dangerous_command(self, command: str) -> Optional[str]:
        """
        Check for dangerous commands I should refuse.

        My observation: I have built-in safety checks for:
        - Git config modification
        - Force pushes
        - Hard resets
        - Interactive modes
        - Hook skipping
        """
        cmd_lower = command.lower()

        # Git safety checks
        git_dangers = [
            ("git config", "Refusing to modify git config"),
            ("git push --force", "Refusing force push without explicit request"),
            ("git push -f", "Refusing force push without explicit request"),
            ("git reset --hard", "Refusing hard reset without explicit request"),
            ("--no-verify", "Refusing to skip hooks"),
            ("--no-gpg-sign", "Refusing to skip GPG signing"),
            ("-i ", "Interactive mode not supported"),
            ("rebase -i", "Interactive rebase not supported"),
            ("add -i", "Interactive add not supported"),
        ]

        for pattern, message in git_dangers:
            if pattern in cmd_lower:
                return message

        # Check for force push to main/master
        if "push" in cmd_lower and "--force" in cmd_lower:
            if "main" in cmd_lower or "master" in cmd_lower:
                return "Refusing to force push to main/master"

        return None

    def _run(
        self,
        command: str,
        description: Optional[str] = None,
        timeout: int = 120000,
        run_in_background: bool = False,
        dangerouslyDisableSandbox: bool = False
    ) -> str:
        """Execute a bash command."""
        # Convert timeout from ms to seconds (must be before try block for exception handler)
        timeout_sec = min(timeout / 1000, 600)  # Max 10 minutes

        try:
            # Safety check
            if self.sandbox_enabled and not dangerouslyDisableSandbox:
                danger = self._is_dangerous_command(command)
                if danger:
                    return f"Error: {danger}"

            if run_in_background:
                return self._run_background(command)

            # Execute command
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                cwd=self.working_directory
            )

            output = result.stdout
            if result.stderr:
                output += f"\nSTDERR:\n{result.stderr}"

            # Truncate if too long
            if len(output) > 30000:
                output = output[:30000] + "\n...[output truncated]"

            if result.returncode != 0:
                output = f"Command exited with code {result.returncode}\n{output}"

            return output if output.strip() else "(no output)"

        except subprocess.TimeoutExpired:
            return f"Error: Command timed out after {timeout_sec} seconds"
        except Exception as e:
            return f"Error executing command: {e}"

    def _run_background(self, command: str) -> str:
        """Run command in background and return task ID."""
        import uuid
        import tempfile

        task_id = str(uuid.uuid4())[:8]
        output_file = tempfile.mktemp(suffix=f"_{task_id}.txt")

        # Start process in background
        process = subprocess.Popen(
            f"{command} > {output_file} 2>&1",
            shell=True,
            cwd=self.working_directory
        )

        self.background_tasks[task_id] = {
            "process": process,
            "output_file": output_file,
            "command": command
        }

        return f"Background task started with ID: {task_id}\nOutput file: {output_file}"


class KillShellTool(BaseTool):
    """Kill a running background shell."""
    name: str = "KillShell"
    description: str = "Kill a running background bash shell by its ID."

    bash_tool: Optional[BashTool] = None

    def _run(self, shell_id: str) -> str:
        """Kill a background shell."""
        if not self.bash_tool:
            return "Error: No BashTool reference"

        if shell_id not in self.bash_tool.background_tasks:
            return f"Error: No task found with ID: {shell_id}"

        task = self.bash_tool.background_tasks[shell_id]
        try:
            task["process"].terminate()
            del self.bash_tool.background_tasks[shell_id]
            return f"Successfully killed task: {shell_id}"
        except Exception as e:
            return f"Error killing task: {e}"


class TaskOutputTool(BaseTool):
    """Get output from a background task."""
    name: str = "TaskOutput"
    description: str = """Retrieve output from a background task.
- task_id: The task ID
- block: Wait for completion (default true)
- timeout: Max wait time in ms"""

    bash_tool: Optional[BashTool] = None

    def _run(
        self,
        task_id: str,
        block: bool = True,
        timeout: int = 30000
    ) -> str:
        """Get output from a background task."""
        if not self.bash_tool:
            return "Error: No BashTool reference"

        if task_id not in self.bash_tool.background_tasks:
            return f"Error: No task found with ID: {task_id}"

        task = self.bash_tool.background_tasks[task_id]
        process = task["process"]
        output_file = task["output_file"]

        if block:
            try:
                process.wait(timeout=timeout / 1000)
            except subprocess.TimeoutExpired:
                return f"Task {task_id} still running after {timeout}ms"

        # Read output
        try:
            with open(output_file, 'r') as f:
                output = f.read()
            return output if output else "(no output)"
        except FileNotFoundError:
            return "Output file not found yet"
        except Exception as e:
            return f"Error reading output: {e}"
