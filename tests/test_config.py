"""Tests for configuration - consolidated."""

import pytest
from claude_code_replica.config import (
    ModelTier,
    MODEL_IDS,
    ToolPermission,
    AgentRuntimeConfig,
    DEVELOPMENT_CONFIG,
    REVIEW_ONLY_CONFIG,
)


class TestAgentRuntimeConfig:
    """Tests for AgentRuntimeConfig - core functionality."""

    def test_defaults_and_model_id(self):
        """Test default config and model ID resolution."""
        config = AgentRuntimeConfig()
        assert config.working_directory == "."
        assert config.model_tier == ModelTier.OPUS
        assert "opus" in config.get_model_id()

    def test_tool_permissions(self):
        """Test tool enabling based on permission level."""
        # Full access
        full = AgentRuntimeConfig(tool_permission=ToolPermission.FULL)
        assert full.is_tool_enabled("Read") is True
        assert full.is_tool_enabled("Write") is True
        assert full.is_tool_enabled("Bash") is True

        # Read-only
        readonly = AgentRuntimeConfig(tool_permission=ToolPermission.READ_ONLY)
        assert readonly.is_tool_enabled("Read") is True
        assert readonly.is_tool_enabled("Write") is False
        assert readonly.is_tool_enabled("Bash") is False

        # None
        none = AgentRuntimeConfig(tool_permission=ToolPermission.NONE)
        assert none.is_tool_enabled("Read") is False

    def test_disabled_tools_override(self):
        """Test that disabled_tools takes precedence."""
        config = AgentRuntimeConfig(
            tool_permission=ToolPermission.FULL,
            disabled_tools=["Bash", "Write"],
        )
        assert config.is_tool_enabled("Read") is True
        assert config.is_tool_enabled("Bash") is False
        assert config.is_tool_enabled("Write") is False


class TestPresetConfigs:
    """Tests for preset configurations."""

    def test_presets_have_expected_properties(self):
        """Verify presets are configured correctly."""
        # Development: full access
        assert DEVELOPMENT_CONFIG.tool_permission == ToolPermission.FULL
        assert DEVELOPMENT_CONFIG.security.sandbox_enabled is True

        # Review: read-only
        assert REVIEW_ONLY_CONFIG.tool_permission == ToolPermission.READ_ONLY
