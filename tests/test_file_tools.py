"""Tests for file operation tools - consolidated."""

import pytest
from pathlib import Path


class TestReadTool:
    """Tests for ReadTool."""

    def test_read_file_with_tracking(self, read_tool, sample_file):
        """Test reading file, line numbers, and tracking."""
        # Check tracking before read
        assert str(sample_file.resolve()) not in read_tool.files_read

        result = read_tool.invoke({"file_path": str(sample_file)})

        # Content present
        assert "line 1" in result
        assert "line 2" in result
        # Line numbers present
        assert "1\t" in result or "1\t" in result
        # Tracking updated
        assert str(sample_file.resolve()) in read_tool.files_read

    def test_read_errors(self, read_tool, temp_dir):
        """Test error cases: nonexistent, relative path, directory."""
        # Nonexistent
        result = read_tool.invoke({"file_path": str(temp_dir / "nonexistent.txt")})
        assert "Error" in result and "not found" in result.lower()

        # Relative path
        result = read_tool.invoke({"file_path": "relative/path.txt"})
        assert "Error" in result and "absolute" in result.lower()

        # Directory
        result = read_tool.invoke({"file_path": str(temp_dir)})
        assert "Error" in result

    def test_read_pagination(self, read_tool, sample_file):
        """Test offset and limit parameters."""
        # With offset
        result = read_tool.invoke({"file_path": str(sample_file), "offset": 1})
        assert "line 1" not in result
        assert "line 2" in result

        # With limit
        result = read_tool.invoke({"file_path": str(sample_file), "limit": 1})
        lines = [l for l in result.split("\n") if l.strip()]
        assert len(lines) == 1


class TestWriteTool:
    """Tests for WriteTool."""

    def test_write_new_file_and_parent_dirs(self, write_tool, temp_dir):
        """Test writing new files and auto-creating directories."""
        # Simple new file
        new_file = temp_dir / "new_file.txt"
        result = write_tool.invoke({"file_path": str(new_file), "content": "Hello"})
        assert "success" in result.lower()
        assert new_file.read_text() == "Hello"

        # Nested directories
        deep_file = temp_dir / "a" / "b" / "c" / "file.txt"
        result = write_tool.invoke({"file_path": str(deep_file), "content": "Deep"})
        assert "success" in result.lower()
        assert deep_file.exists()

    def test_write_requires_read_first(self, read_tool, write_tool, sample_file):
        """Test that existing files must be read before writing."""
        # Without read
        result = write_tool.invoke({"file_path": str(sample_file), "content": "New"})
        assert "Error" in result and "Read" in result

        # After read
        read_tool.invoke({"file_path": str(sample_file)})
        result = write_tool.invoke({"file_path": str(sample_file), "content": "New"})
        assert "success" in result.lower()


class TestEditTool:
    """Tests for EditTool."""

    def test_edit_requires_read_first(self, edit_tool, sample_file):
        """Test that files must be read before editing."""
        result = edit_tool.invoke({
            "file_path": str(sample_file),
            "old_string": "line 1",
            "new_string": "LINE ONE",
        })
        assert "Error" in result and "Read" in result

    def test_edit_basic_and_errors(self, read_tool, edit_tool, sample_file):
        """Test basic edit and error cases."""
        read_tool.invoke({"file_path": str(sample_file)})

        # Successful edit
        result = edit_tool.invoke({
            "file_path": str(sample_file),
            "old_string": "line 1",
            "new_string": "LINE ONE",
        })
        assert "success" in result.lower()
        assert "LINE ONE" in sample_file.read_text()

        # String not found
        result = edit_tool.invoke({
            "file_path": str(sample_file),
            "old_string": "nonexistent",
            "new_string": "replacement",
        })
        assert "Error" in result and "not found" in result.lower()

    def test_edit_uniqueness_and_replace_all(self, read_tool, edit_tool, temp_dir):
        """Test non-unique string handling and replace_all."""
        dup_file = temp_dir / "duplicates.txt"
        dup_file.write_text("word word word")
        read_tool.invoke({"file_path": str(dup_file)})

        # Non-unique rejected
        result = edit_tool.invoke({
            "file_path": str(dup_file),
            "old_string": "word",
            "new_string": "WORD",
        })
        assert "Error" in result and "3" in result

        # replace_all works
        result = edit_tool.invoke({
            "file_path": str(dup_file),
            "old_string": "word",
            "new_string": "WORD",
            "replace_all": True,
        })
        assert "success" in result.lower()
        assert dup_file.read_text() == "WORD WORD WORD"


class TestGlobTool:
    """Tests for GlobTool."""

    def test_glob_patterns(self, glob_tool, nested_files):
        """Test glob pattern matching."""
        # Recursive Python files
        result = glob_tool.invoke({"pattern": "**/*.py", "path": str(nested_files)})
        assert "main.py" in result
        assert "app.py" in result
        assert "README.md" not in result

        # Specific directory
        result = glob_tool.invoke({"pattern": "*.py", "path": str(nested_files / "src")})
        assert "app.py" in result
        assert "main.py" not in result  # main.py is in root

        # No matches
        result = glob_tool.invoke({"pattern": "*.xyz", "path": str(nested_files)})
        assert "No files found" in result


class TestGrepTool:
    """Tests for GrepTool."""

    def test_grep_search(self, grep_tool, sample_python_file, nested_files):
        """Test grep pattern searching."""
        # Find pattern
        result = grep_tool.invoke({"pattern": "def hello", "path": str(sample_python_file.parent)})
        assert "sample.py" in result

        # No matches
        result = grep_tool.invoke({"pattern": "xyznonexistent", "path": str(nested_files)})
        assert "No matches" in result

        # With glob filter
        result = grep_tool.invoke({"pattern": "#", "path": str(nested_files), "glob": "*.py"})
        assert ".py" in result
        assert "README.md" not in result
