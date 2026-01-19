"""
Simple Terminal UI for Claude Code Replica

A minimal TUI for manual integration testing using rich + prompt_toolkit.
Provides:
- User input loop with command history
- Markdown rendering for responses
- Spinner while thinking
- Commands: /quit, /reset, /todos, /verbose
- Tool call display (when verbose)
- Backend selection (anthropic or ollama)

Configuration via .env file:
    CLAUDE_BACKEND=ollama|anthropic (default: anthropic)
    ANTHROPIC_API_KEY=your-key (required for anthropic backend)
    OLLAMA_BASE_URL=http://localhost:11434 (default for ollama)
    OLLAMA_MODEL=qwen3:32b (default for ollama)
"""

import os
import sys
from typing import Optional, Literal

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.spinner import Spinner
from rich.live import Live
from rich.syntax import Syntax
from rich.text import Text
from prompt_toolkit import PromptSession
from prompt_toolkit.history import FileHistory
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from dotenv import load_dotenv
import difflib

from .agent import create_claude_code_agent, create_ollama_agent

# Backend type
Backend = Literal["anthropic", "ollama"]


class TUI:
    """
    Terminal User Interface for Claude Code Replica.

    Provides an interactive shell for testing the agent with:
    - Rich markdown output formatting
    - Command history persistence
    - Spinner during agent processing
    - Verbose mode for tool call visibility
    - Backend selection (anthropic or ollama)
    """

    def __init__(
        self,
        backend: Backend = "anthropic",
        api_key: Optional[str] = None,
        ollama_base_url: str = "http://localhost:11434",
        ollama_model: str = "qwen3:32b",
        working_directory: str = ".",
        history_file: Optional[str] = None
    ):
        self.console = Console()
        self.working_directory = os.path.abspath(working_directory)
        self.verbose = False
        self.backend = backend

        # Create agent based on backend
        if backend == "ollama":
            self.agent = create_ollama_agent(
                base_url=ollama_base_url,
                model=ollama_model,
                working_directory=self.working_directory,
                sandbox_enabled=True
            )
            self.backend_info = f"ollama ({ollama_model} @ {ollama_base_url})"
        else:
            if not api_key:
                raise ValueError("api_key is required for anthropic backend")
            self.agent = create_claude_code_agent(
                api_key=api_key,
                working_directory=self.working_directory,
                sandbox_enabled=True
            )
            self.backend_info = "anthropic (claude-opus-4-5)"

        # Set up tool call callback for verbose mode
        self.agent.on_tool_call = self._on_tool_call

        # Set up tool approval callback
        self.agent.on_tool_approval = self._get_tool_approval

        # Track Live context for pausing during approval
        self._live_context: Optional[Live] = None

        # Set up prompt session with history
        if history_file is None:
            history_file = os.path.expanduser("~/.claude_code_replica_history")

        self.session: PromptSession = PromptSession(
            history=FileHistory(history_file),
            auto_suggest=AutoSuggestFromHistory(),
        )

    def _on_tool_call(self, name: str, args: dict) -> None:
        """Callback when a tool is called (only shown in verbose mode)."""
        if self.verbose:
            args_str = ", ".join(f"{k}={repr(v)[:50]}" for k, v in args.items())
            self.console.print(f"  [dim cyan]> {name}({args_str})[/dim cyan]")

    def _get_tool_approval(self, name: str, args: dict) -> bool:
        """
        Show approval UI for dangerous tools.

        Returns True if approved, False if rejected.
        """
        # Pause the spinner if active
        if self._live_context:
            self._live_context.stop()

        self.console.print()

        if name == "Edit":
            self._show_edit_approval(args)
        elif name == "Write":
            self._show_write_approval(args)
        elif name == "Bash":
            self._show_bash_approval(args)
        else:
            self.console.print(Panel(
                f"Tool: [cyan]{name}[/cyan]\n"
                f"Args: {args}",
                title="Tool Approval Required",
                border_style="yellow"
            ))

        # Get user input
        try:
            response = self.session.prompt(
                "[y/n] Approve? ",
            ).strip().lower()
            approved = response in ("y", "yes")
        except (KeyboardInterrupt, EOFError):
            approved = False

        if approved:
            self.console.print("[green]Approved[/green]")
        else:
            self.console.print("[red]Rejected[/red]")

        # Resume spinner
        if self._live_context:
            self._live_context.start()

        return approved

    def _show_edit_approval(self, args: dict) -> None:
        """Show diff for Edit tool approval."""
        file_path = args.get("file_path", "unknown")
        old_string = args.get("old_string", "")
        new_string = args.get("new_string", "")
        replace_all = args.get("replace_all", False)

        # Generate unified diff
        old_lines = old_string.splitlines(keepends=True)
        new_lines = new_string.splitlines(keepends=True)
        diff = list(difflib.unified_diff(
            old_lines, new_lines,
            fromfile="before", tofile="after",
            lineterm=""
        ))

        # Format diff with colors
        diff_text = Text()
        for line in diff:
            if line.startswith("+") and not line.startswith("+++"):
                diff_text.append(line.rstrip() + "\n", style="green")
            elif line.startswith("-") and not line.startswith("---"):
                diff_text.append(line.rstrip() + "\n", style="red")
            elif line.startswith("@@"):
                diff_text.append(line.rstrip() + "\n", style="cyan")
            else:
                diff_text.append(line.rstrip() + "\n")

        mode = "replace all occurrences" if replace_all else "replace first occurrence"
        self.console.print(Panel(
            f"[bold]File:[/bold] [cyan]{file_path}[/cyan]\n"
            f"[bold]Mode:[/bold] {mode}\n\n"
            f"[bold]Changes:[/bold]\n" + diff_text.plain if diff_text.plain else "(no visible diff)",
            title="[yellow]Edit Approval Required[/yellow]",
            border_style="yellow"
        ))

    def _show_write_approval(self, args: dict) -> None:
        """Show content preview for Write tool approval."""
        file_path = args.get("file_path", "unknown")
        content = args.get("content", "")

        # Truncate long content
        max_lines = 20
        lines = content.splitlines()
        if len(lines) > max_lines:
            preview = "\n".join(lines[:max_lines])
            preview += f"\n\n... ({len(lines) - max_lines} more lines)"
        else:
            preview = content

        # Detect language for syntax highlighting
        ext = os.path.splitext(file_path)[1].lstrip(".")
        lang_map = {"py": "python", "js": "javascript", "ts": "typescript", "md": "markdown"}
        lang = lang_map.get(ext, ext) or "text"

        self.console.print(Panel(
            f"[bold]File:[/bold] [cyan]{file_path}[/cyan]\n"
            f"[bold]Size:[/bold] {len(content)} chars, {len(lines)} lines\n\n"
            f"[bold]Content:[/bold]",
            title="[yellow]Write Approval Required[/yellow]",
            border_style="yellow"
        ))
        self.console.print(Syntax(preview, lang, theme="monokai", line_numbers=True))

    def _show_bash_approval(self, args: dict) -> None:
        """Show command for Bash tool approval."""
        command = args.get("command", "")
        description = args.get("description", "")
        timeout = args.get("timeout", 120000)
        background = args.get("run_in_background", False)

        info = f"[bold]Command:[/bold]\n[cyan]{command}[/cyan]\n"
        if description:
            info += f"\n[bold]Description:[/bold] {description}\n"
        info += f"\n[bold]Timeout:[/bold] {timeout}ms"
        if background:
            info += "\n[bold]Mode:[/bold] [yellow]Background[/yellow]"

        self.console.print(Panel(
            info,
            title="[yellow]Bash Approval Required[/yellow]",
            border_style="yellow"
        ))

    def print_welcome(self) -> None:
        """Print the welcome banner."""
        self.console.print()
        self.console.print(Panel.fit(
            "[bold blue]Claude Code Replica[/bold blue]\n"
            "[dim]A LangChain implementation for testing[/dim]\n\n"
            f"Backend: [yellow]{self.backend_info}[/yellow]\n"
            f"Working directory: [cyan]{self.working_directory}[/cyan]\n\n"
            "Commands: [green]/quit[/green] [green]/reset[/green] "
            "[green]/todos[/green] [green]/verbose[/green] [green]/help[/green]",
            border_style="blue"
        ))
        self.console.print()

    def print_response(self, response: str) -> None:
        """Print an agent response with markdown formatting."""
        if response.strip():
            self.console.print()
            self.console.print(Markdown(response))
            self.console.print()

    def print_tool_call(self, name: str, args: dict) -> None:
        """Print a tool call (used in verbose mode)."""
        args_preview = {k: str(v)[:100] + "..." if len(str(v)) > 100 else v
                        for k, v in args.items()}
        self.console.print(f"  [dim]Tool: {name}[/dim]")
        for k, v in args_preview.items():
            self.console.print(f"    [dim]{k}: {v}[/dim]")

    def handle_command(self, cmd: str) -> bool:
        """
        Handle a slash command.

        Returns True if the command was handled, False otherwise.
        """
        cmd = cmd.strip().lower()

        if cmd in ("/quit", "/exit", "/q"):
            self.console.print("[yellow]Goodbye![/yellow]")
            return True

        elif cmd == "/reset":
            self.agent.reset()
            self.console.print("[green]Agent state reset (conversation, todos, tools).[/green]")
            return True

        elif cmd == "/clear":
            msg_count = self.agent.get_message_count()
            self.agent.clear_messages()
            self.console.print(f"[green]Cleared {msg_count} messages. Todos preserved.[/green]")
            return True

        elif cmd == "/tokens":
            usage = self.agent.get_token_usage()
            self.console.print(Panel(
                f"Last request:  [cyan]{usage['last_input']:,}[/cyan] in / "
                f"[cyan]{usage['last_output']:,}[/cyan] out = "
                f"[yellow]{usage['last_total']:,}[/yellow] total\n"
                f"Session total: [cyan]{usage['total_input']:,}[/cyan] in / "
                f"[cyan]{usage['total_output']:,}[/cyan] out = "
                f"[yellow]{usage['total']:,}[/yellow] total",
                title="Token Usage",
                border_style="cyan"
            ))
            return True

        elif cmd == "/todos":
            summary = self.agent.get_todo_summary()
            self.console.print(Panel(summary, title="Todos", border_style="cyan"))
            return True

        elif cmd == "/verbose":
            self.verbose = not self.verbose
            status = "enabled" if self.verbose else "disabled"
            self.console.print(f"[green]Verbose mode {status}.[/green]")
            return True

        elif cmd == "/help":
            self.console.print(Panel(
                "[green]/quit[/green], [green]/exit[/green], [green]/q[/green] - Exit the TUI\n"
                "[green]/reset[/green] - Full reset (conversation, todos, tools)\n"
                "[green]/clear[/green] - Clear conversation only (keeps todos)\n"
                "[green]/tokens[/green] - Show token usage statistics\n"
                "[green]/todos[/green] - Show current todo list\n"
                "[green]/verbose[/green] - Toggle verbose mode (show tool calls)\n"
                "[green]/help[/green] - Show this help message",
                title="Commands",
                border_style="green"
            ))
            return True

        return False

    def process_input(self, user_input: str) -> bool:
        """
        Process user input.

        Returns True if should exit, False to continue.
        """
        user_input = user_input.strip()

        if not user_input:
            return False

        # Handle commands
        if user_input.startswith("/"):
            if user_input.lower() in ("/quit", "/exit", "/q"):
                self.console.print("[yellow]Goodbye![/yellow]")
                return True
            self.handle_command(user_input)
            return False

        # Process with agent (track Live context for approval pausing)
        self._live_context = Live(Spinner("dots", text="Thinking..."), console=self.console, refresh_per_second=10)
        with self._live_context:
            try:
                response = self.agent.process_message(user_input)
            except Exception as e:
                self.console.print(f"[red]Error: {e}[/red]")
                self._live_context = None
                return False
        self._live_context = None

        self.print_response(response)

        # Show token usage after response
        usage = self.agent.get_token_usage()
        if usage['last_total'] > 0:
            self.console.print(
                f"[dim]Tokens: {usage['last_input']:,} in / {usage['last_output']:,} out "
                f"({usage['last_total']:,} total) | "
                f"Session: {usage['total']:,}[/dim]"
            )

        return False

    def run(self) -> None:
        """Run the main TUI loop."""
        self.print_welcome()

        while True:
            try:
                # Get user input
                user_input = self.session.prompt("> ").strip()

                if self.process_input(user_input):
                    break

            except KeyboardInterrupt:
                self.console.print("\n[yellow]Use /quit to exit[/yellow]")
                continue
            except EOFError:
                self.console.print("\n[yellow]Goodbye![/yellow]")
                break


def run_tui(
    backend: Optional[Backend] = None,
    api_key: Optional[str] = None,
    ollama_base_url: Optional[str] = None,
    ollama_model: Optional[str] = None,
    working_directory: str = "."
) -> None:
    """
    Entry point for the TUI.

    Can be run as:
    - python -m claude_code_replica.tui
    - claude-code-replica (after pip install)

    Configuration is read from .env file and environment variables:
        CLAUDE_BACKEND: "anthropic" or "ollama" (default: anthropic)
        ANTHROPIC_API_KEY: Required for anthropic backend
        OLLAMA_BASE_URL: Ollama server URL (default: http://localhost:11434)
        OLLAMA_MODEL: Ollama model name (default: qwen3:32b)

    Args:
        backend: Backend to use ("anthropic" or "ollama"). Overrides env var.
        api_key: Anthropic API key. Overrides env var.
        ollama_base_url: Ollama server URL. Overrides env var.
        ollama_model: Ollama model name. Overrides env var.
        working_directory: Working directory for the agent.
    """
    # Load .env file from current directory and working directory
    load_dotenv()
    load_dotenv(os.path.join(working_directory, ".env"))

    # Determine backend (CLI arg > env var > default)
    if backend is None:
        backend_str = os.environ.get("CLAUDE_BACKEND", "anthropic").lower()
        if backend_str not in ("anthropic", "ollama"):
            print(f"Error: Invalid CLAUDE_BACKEND '{backend_str}'. Must be 'anthropic' or 'ollama'.")
            sys.exit(1)
        backend = backend_str  # type: ignore

    # Get configuration based on backend
    if backend == "ollama":
        if ollama_base_url is None:
            ollama_base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
        if ollama_model is None:
            ollama_model = os.environ.get("OLLAMA_MODEL", "qwen3:32b")

        tui = TUI(
            backend="ollama",
            ollama_base_url=ollama_base_url,
            ollama_model=ollama_model,
            working_directory=working_directory
        )
    else:
        # Anthropic backend
        if api_key is None:
            api_key = os.environ.get("ANTHROPIC_API_KEY")

        if not api_key:
            print("Error: ANTHROPIC_API_KEY environment variable not set.")
            print("Set it with: export ANTHROPIC_API_KEY=your-key")
            print("Or use --backend ollama to use Ollama instead.")
            sys.exit(1)

        tui = TUI(
            backend="anthropic",
            api_key=api_key,
            working_directory=working_directory
        )

    tui.run()


def main() -> None:
    """
    CLI entry point for the TUI.

    This is the function called by the `claude-code-replica` console script.
    """
    import argparse

    parser = argparse.ArgumentParser(
        description="Claude Code Replica TUI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Environment variables (can also be set in .env file):
  CLAUDE_BACKEND      Backend to use: "anthropic" or "ollama" (default: anthropic)
  ANTHROPIC_API_KEY   API key for Anthropic backend
  OLLAMA_BASE_URL     Ollama server URL (default: http://localhost:11434)
  OLLAMA_MODEL        Ollama model name (default: qwen3:32b)
"""
    )
    parser.add_argument(
        "-d", "--directory",
        default=".",
        help="Working directory (default: current directory)"
    )
    parser.add_argument(
        "-b", "--backend",
        choices=["anthropic", "ollama"],
        default=None,
        help="Backend to use (default: from CLAUDE_BACKEND env var, or anthropic)"
    )
    parser.add_argument(
        "--ollama-url",
        default=None,
        help="Ollama server URL (default: from OLLAMA_BASE_URL env var)"
    )
    parser.add_argument(
        "--ollama-model",
        default=None,
        help="Ollama model name (default: from OLLAMA_MODEL env var)"
    )
    args = parser.parse_args()

    run_tui(
        backend=args.backend,
        ollama_base_url=args.ollama_url,
        ollama_model=args.ollama_model,
        working_directory=args.directory
    )


if __name__ == "__main__":
    main()
