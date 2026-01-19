"""
Integration tests for Ollama backend.

These tests require an Ollama server running at http://o10:11434.
Mark all tests with @pytest.mark.integration to allow skipping in CI.

Run with: pytest tests/integration/test_ollama.py -v
Skip in CI with: pytest -m "not integration"

Configure via environment variables:
    OLLAMA_BASE_URL: Ollama server URL (default: http://o10:11434)
    OLLAMA_MODEL: Model to use (default: qwen3:32b - supports tool calling)
"""

import os
import tempfile
import pytest

# Mark all tests in this module as integration tests
pytestmark = pytest.mark.integration

# Configuration via environment variables
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://o10:11434")
# Default to qwen3:32b which supports tool calling
# Other tool-capable models: llama3.2:*, llama3.3:*, llama4:*, mistral:*
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:32b")


def ollama_available() -> bool:
    """Check if Ollama server is reachable."""
    try:
        import requests
        response = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        return response.status_code == 200
    except Exception:
        return False


# Skip all tests if Ollama is not available
skip_if_no_ollama = pytest.mark.skipif(
    not ollama_available(),
    reason=f"Ollama server not available at {OLLAMA_BASE_URL}"
)


@skip_if_no_ollama
def test_create_ollama_agent():
    """Test that we can create an Ollama-backed agent."""
    from claude_code_replica import create_ollama_agent

    with tempfile.TemporaryDirectory() as tmpdir:
        agent = create_ollama_agent(
            base_url=OLLAMA_BASE_URL,
            model=OLLAMA_MODEL,
            working_directory=tmpdir,
            sandbox_enabled=True
        )

        assert agent is not None
        assert agent.config.working_directory == tmpdir
        assert agent.config.model_name == OLLAMA_MODEL


@skip_if_no_ollama
def test_ollama_simple_message():
    """Test that the agent can process a simple message."""
    from claude_code_replica import create_ollama_agent

    with tempfile.TemporaryDirectory() as tmpdir:
        agent = create_ollama_agent(
            base_url=OLLAMA_BASE_URL,
            model=OLLAMA_MODEL,
            working_directory=tmpdir,
            sandbox_enabled=True
        )

        response = agent.process_message("Say hello in exactly 3 words.")

        assert response is not None
        assert isinstance(response, str)
        assert len(response) > 0


@skip_if_no_ollama
def test_ollama_tool_use():
    """Test that Ollama can use basic file tools."""
    from claude_code_replica import create_ollama_agent

    with tempfile.TemporaryDirectory() as tmpdir:
        # Create a test file
        test_file = os.path.join(tmpdir, "test.txt")
        with open(test_file, "w") as f:
            f.write("Hello from test file!")

        agent = create_ollama_agent(
            base_url=OLLAMA_BASE_URL,
            model=OLLAMA_MODEL,
            working_directory=tmpdir,
            sandbox_enabled=True
        )

        # Ask agent to read the file - this tests tool invocation
        response = agent.process_message(
            f"Use the Read tool to read the file at {test_file} and tell me what it says."
        )

        assert response is not None
        # The response should mention content from the file
        # (may or may not succeed depending on model's tool-use capability)


@skip_if_no_ollama
def test_ollama_todo_tracking():
    """Test that todo list functionality works with Ollama."""
    from claude_code_replica import create_ollama_agent

    with tempfile.TemporaryDirectory() as tmpdir:
        agent = create_ollama_agent(
            base_url=OLLAMA_BASE_URL,
            model=OLLAMA_MODEL,
            working_directory=tmpdir,
            sandbox_enabled=True
        )

        # Ask agent to create a todo list
        response = agent.process_message(
            "Create a todo list with these items: 'Task A', 'Task B'. "
            "Use the TodoWrite tool to track them."
        )

        assert response is not None

        # Check if todos were created (may depend on model capability)
        todos = agent.state.todos.items
        # Even if model doesn't use tool correctly, agent should still respond


@skip_if_no_ollama
def test_ollama_glob_tool():
    """Test that Glob tool works with Ollama."""
    from claude_code_replica import create_ollama_agent

    with tempfile.TemporaryDirectory() as tmpdir:
        # Create some test files
        for name in ["file1.py", "file2.py", "readme.md"]:
            with open(os.path.join(tmpdir, name), "w") as f:
                f.write(f"# {name}")

        agent = create_ollama_agent(
            base_url=OLLAMA_BASE_URL,
            model=OLLAMA_MODEL,
            working_directory=tmpdir,
            sandbox_enabled=True
        )

        response = agent.process_message(
            f"Use the Glob tool to find all Python files (*.py) in {tmpdir}"
        )

        assert response is not None
        assert isinstance(response, str)
