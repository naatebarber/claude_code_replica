"""
Configuration for Claude Code Replica

My observation about configuration:
1. Working directory - where file operations happen
2. Sandbox mode - blocks dangerous commands
3. Model selection - different models for different purposes
4. Tool restrictions - what's available

This mirrors how I observe my own environment constraints.
"""

from typing import Optional
from pydantic import BaseModel, Field
from enum import Enum


class ModelTier(str, Enum):
    """
    Model tiers available.

    My observation: I can be run on different models:
    - opus: Most capable, for complex tasks
    - sonnet: Balanced, good default
    - haiku: Fast, for simple tasks
    """
    OPUS = "opus"
    SONNET = "sonnet"
    HAIKU = "haiku"


MODEL_IDS = {
    ModelTier.OPUS: "claude-opus-4-5-20251101",
    ModelTier.SONNET: "claude-sonnet-4-20250514",
    ModelTier.HAIKU: "claude-3-5-haiku-20241022",
}


class ToolPermission(str, Enum):
    """Tool permission levels."""
    FULL = "full"          # All tools available
    READ_ONLY = "read_only"  # Only read tools
    NONE = "none"          # No tools


class SecurityConfig(BaseModel):
    """
    Security configuration.

    My observation: I have safety constraints:
    - Sandbox mode blocks dangerous bash
    - Read-before-edit prevents blind changes
    - Plan mode enforces read-only
    """
    sandbox_enabled: bool = True
    require_read_before_edit: bool = True
    allow_git_force_push: bool = False
    allow_git_config_modify: bool = False
    blocked_commands: list[str] = Field(default_factory=lambda: [
        "rm -rf /",
        "mkfs",
        "> /dev/sda",
    ])


class ContextConfig(BaseModel):
    """
    Context management configuration.

    My observation: I have unlimited context through summarization.
    This controls how that works.
    """
    max_messages_before_summarize: int = 50
    summarization_enabled: bool = True
    preserve_last_n_messages: int = 10


class AgentRuntimeConfig(BaseModel):
    """
    Full runtime configuration.

    This is the complete config that controls my behavior.
    """
    # Core settings
    working_directory: str = "."
    model_tier: ModelTier = ModelTier.OPUS

    # Security
    security: SecurityConfig = Field(default_factory=SecurityConfig)

    # Context
    context: ContextConfig = Field(default_factory=ContextConfig)

    # Execution limits
    max_turns_per_message: int = 50
    max_subagent_turns: int = 20
    timeout_seconds: int = 600

    # Tool configuration
    tool_permission: ToolPermission = ToolPermission.FULL
    disabled_tools: list[str] = Field(default_factory=list)

    # Behavior flags
    auto_enter_plan_mode: bool = False
    verbose_tool_output: bool = False
    track_file_reads: bool = True

    def get_model_id(self) -> str:
        """Get the full model ID for the configured tier."""
        return MODEL_IDS.get(self.model_tier, MODEL_IDS[ModelTier.OPUS])

    def is_tool_enabled(self, tool_name: str) -> bool:
        """Check if a tool is enabled."""
        if self.tool_permission == ToolPermission.NONE:
            return False

        if tool_name in self.disabled_tools:
            return False

        if self.tool_permission == ToolPermission.READ_ONLY:
            read_only = ["Read", "Glob", "Grep", "WebFetch", "WebSearch"]
            return tool_name in read_only

        return True


# Default configurations for different use cases

DEVELOPMENT_CONFIG = AgentRuntimeConfig(
    model_tier=ModelTier.OPUS,
    security=SecurityConfig(sandbox_enabled=True),
    tool_permission=ToolPermission.FULL,
)

REVIEW_ONLY_CONFIG = AgentRuntimeConfig(
    model_tier=ModelTier.SONNET,
    security=SecurityConfig(sandbox_enabled=True),
    tool_permission=ToolPermission.READ_ONLY,
)

EXPLORATION_CONFIG = AgentRuntimeConfig(
    model_tier=ModelTier.HAIKU,
    security=SecurityConfig(sandbox_enabled=True),
    tool_permission=ToolPermission.READ_ONLY,
    disabled_tools=["Bash"],
)
