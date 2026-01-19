"""
File Operation Tools for Claude Code Replica

My observation about how I use file tools:
1. Read - ALWAYS read before editing (I get errors if I don't)
2. Write - For new files only, prefer Edit for existing
3. Edit - Exact string replacement, must be unique
4. Glob - Pattern matching for finding files
5. Grep - Content search with ripgrep semantics

Key constraint: I must READ a file before I can EDIT or WRITE to it.
This prevents blind modifications.
"""

import os
import glob as glob_module
import re
import subprocess
from pathlib import Path
from typing import Optional
from langchain_core.tools import BaseTool
from pydantic import Field


def is_path_within_directory(file_path: Path, directory: Path) -> bool:
    """Check if file_path is within directory (no escape via .. or symlinks)."""
    try:
        # Resolve both paths to handle symlinks and ..
        resolved_file = file_path.resolve()
        resolved_dir = directory.resolve()
        # Check if file path starts with directory path
        return str(resolved_file).startswith(str(resolved_dir) + os.sep) or resolved_file == resolved_dir
    except (OSError, ValueError):
        return False


class ReadTool(BaseTool):
    """
    Read file contents.

    My usage pattern:
    - Always read before editing
    - Can read images (multimodal)
    - Can read PDFs, Jupyter notebooks
    - Returns line numbers (cat -n format)
    - Handles pagination with offset/limit

    I observe that I MUST use absolute paths.
    """
    name: str = "Read"
    description: str = """Reads a file from the filesystem.
- file_path must be absolute, not relative
- Returns up to 2000 lines by default
- Use offset/limit for pagination
- Lines longer than 2000 chars are truncated
- Results include line numbers (cat -n format)
- Can read images, PDFs, Jupyter notebooks"""

    # Track which files have been read (for Edit/Write validation)
    files_read: set = Field(default_factory=set)

    def _run(
        self,
        file_path: str,
        offset: Optional[int] = None,
        limit: Optional[int] = None
    ) -> str:
        """Read file contents with optional pagination."""
        try:
            path = Path(file_path)
            if not path.is_absolute():
                return f"Error: file_path must be absolute, got: {file_path}"

            if not path.exists():
                return f"Error: File not found: {file_path}"

            if not path.is_file():
                return f"Error: Not a file (use ls for directories): {file_path}"

            # Track that we've read this file
            self.files_read.add(str(path.resolve()))

            with open(path, 'r', encoding='utf-8', errors='replace') as f:
                lines = f.readlines()

            # Apply pagination
            start = offset or 0
            end = start + (limit or 2000)
            selected_lines = lines[start:end]

            # Format with line numbers (cat -n style)
            result = []
            for i, line in enumerate(selected_lines, start=start + 1):
                # Truncate long lines
                if len(line) > 2000:
                    line = line[:2000] + "...[truncated]\n"
                result.append(f"{i:6}\t{line.rstrip()}")

            return "\n".join(result)

        except Exception as e:
            return f"Error reading file: {e}"


class WriteTool(BaseTool):
    """
    Write/create a file.

    My usage pattern:
    - Only for NEW files or complete overwrites
    - Must have READ the file first if it exists
    - Prefer Edit for modifications
    - Never create documentation unless asked
    - Cannot write outside working_directory
    """
    name: str = "Write"
    description: str = """Writes a file to the filesystem.
- Overwrites existing files
- MUST use Read first on existing files
- Prefer Edit for modifications
- NEVER create docs/README unless requested
- file_path must be absolute
- Cannot write outside working directory"""

    # Reference to Read tool to check if file was read
    read_tool: Optional[ReadTool] = None
    # Working directory restriction
    working_directory: Optional[str] = None

    def _run(self, file_path: str, content: str) -> str:
        """Write content to file."""
        try:
            path = Path(file_path)
            if not path.is_absolute():
                return f"Error: file_path must be absolute, got: {file_path}"

            # Check working directory restriction
            if self.working_directory:
                working_dir = Path(self.working_directory)
                if not is_path_within_directory(path, working_dir):
                    return f"Error: Cannot write outside working directory ({self.working_directory}): {file_path}"

            # Check if file exists and hasn't been read
            if path.exists() and self.read_tool:
                if str(path.resolve()) not in self.read_tool.files_read:
                    return f"Error: Must Read file before writing to it: {file_path}"

            # Create parent directories if needed
            path.parent.mkdir(parents=True, exist_ok=True)

            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)

            return f"File created successfully at: {file_path}"

        except Exception as e:
            return f"Error writing file: {e}"


class EditTool(BaseTool):
    """
    Edit a file via exact string replacement.

    My critical observations:
    1. MUST read file first (enforced)
    2. old_string must be UNIQUE in file (or use replace_all)
    3. Preserve exact indentation from Read output
    4. new_string must differ from old_string
    5. Cannot edit files outside working_directory

    This is my primary editing mechanism - surgical text replacement.
    """
    name: str = "Edit"
    description: str = """Performs exact string replacements in files.
- MUST use Read first (will error otherwise)
- old_string must be unique in file (or use replace_all=true)
- Preserve exact indentation from Read output
- new_string must differ from old_string
- Only use emojis if user requests
- Cannot edit outside working directory"""

    read_tool: Optional[ReadTool] = None
    working_directory: Optional[str] = None

    def _run(
        self,
        file_path: str,
        old_string: str,
        new_string: str,
        replace_all: bool = False
    ) -> str:
        """Replace old_string with new_string in file."""
        try:
            path = Path(file_path)
            if not path.is_absolute():
                return f"Error: file_path must be absolute"

            # Check working directory restriction
            if self.working_directory:
                working_dir = Path(self.working_directory)
                if not is_path_within_directory(path, working_dir):
                    return f"Error: Cannot edit outside working directory ({self.working_directory}): {file_path}"

            # Enforce read-before-edit
            if self.read_tool and str(path.resolve()) not in self.read_tool.files_read:
                return f"Error: Must Read file before editing: {file_path}"

            if not path.exists():
                return f"Error: File not found: {file_path}"

            if old_string == new_string:
                return "Error: new_string must be different from old_string"

            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()

            # Check uniqueness
            count = content.count(old_string)
            if count == 0:
                return f"Error: old_string not found in file"
            if count > 1 and not replace_all:
                return f"Error: old_string appears {count} times. Use replace_all=true or provide more context to make it unique."

            # Perform replacement
            if replace_all:
                new_content = content.replace(old_string, new_string)
            else:
                new_content = content.replace(old_string, new_string, 1)

            with open(path, 'w', encoding='utf-8') as f:
                f.write(new_content)

            replacements = count if replace_all else 1
            return f"Successfully edited {file_path} ({replacements} replacement(s))"

        except Exception as e:
            return f"Error editing file: {e}"


class GlobTool(BaseTool):
    """
    Find files by pattern.

    My usage:
    - Use instead of `find` command
    - Supports ** for recursive matching
    - Returns files sorted by modification time
    - Use for locating files before reading
    """
    name: str = "Glob"
    description: str = """Fast file pattern matching.
- Supports glob patterns like "**/*.js" or "src/**/*.ts"
- Returns matching file paths sorted by modification time
- Use instead of find command
- Use for finding files by name patterns"""

    def _run(self, pattern: str, path: Optional[str] = None) -> str:
        """Find files matching glob pattern."""
        try:
            base_path = Path(path) if path else Path.cwd()

            # Handle recursive patterns
            if "**" in pattern:
                matches = list(base_path.glob(pattern))
            else:
                matches = list(base_path.glob(pattern))

            # Filter to files only and sort by mtime
            files = [m for m in matches if m.is_file()]
            files.sort(key=lambda f: f.stat().st_mtime, reverse=True)

            if not files:
                return f"No files found matching pattern: {pattern}"

            return "\n".join(str(f) for f in files[:100])  # Limit results

        except Exception as e:
            return f"Error in glob: {e}"


class GrepTool(BaseTool):
    """
    Search file contents.

    My usage:
    - Use instead of grep/rg commands
    - Supports full regex
    - Three output modes: content, files_with_matches, count
    - Can filter by glob pattern or file type
    """
    name: str = "Grep"
    description: str = """Search tool built on ripgrep.
- ALWAYS use Grep instead of grep/rg commands
- Supports full regex syntax
- Filter with glob parameter or type parameter
- Output modes: content, files_with_matches (default), count
- Use -A/-B/-C for context lines (with content mode)
- Pattern uses ripgrep syntax (escape literal braces)"""

    def _run(
        self,
        pattern: str,
        path: Optional[str] = None,
        glob: Optional[str] = None,
        type: Optional[str] = None,
        output_mode: str = "files_with_matches",
        case_insensitive: bool = False,
        context_after: int = 0,
        context_before: int = 0,
        context: int = 0,
        head_limit: int = 0
    ) -> str:
        """Search for pattern in files."""
        try:
            base_path = path or "."
            cmd = ["rg", pattern, base_path]

            # Add options
            if glob:
                cmd.extend(["--glob", glob])
            if type:
                cmd.extend(["--type", type])
            if case_insensitive:
                cmd.append("-i")

            if output_mode == "files_with_matches":
                cmd.append("-l")
            elif output_mode == "count":
                cmd.append("-c")
            else:  # content mode
                cmd.append("-n")
                if context:
                    cmd.extend(["-C", str(context)])
                if context_after:
                    cmd.extend(["-A", str(context_after)])
                if context_before:
                    cmd.extend(["-B", str(context_before)])

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )

            output = result.stdout.strip()
            if not output:
                return f"No matches found for pattern: {pattern}"

            # Apply head limit
            if head_limit > 0:
                lines = output.split("\n")
                output = "\n".join(lines[:head_limit])

            return output

        except subprocess.TimeoutExpired:
            return "Error: Search timed out"
        except FileNotFoundError:
            # Fallback to Python regex if rg not available
            return self._python_grep(pattern, path, glob)
        except Exception as e:
            return f"Error in grep: {e}"

    def _python_grep(self, pattern: str, path: Optional[str], glob_pattern: Optional[str]) -> str:
        """Fallback grep implementation in pure Python."""
        try:
            base = Path(path) if path else Path.cwd()
            file_pattern = glob_pattern or "**/*"

            matches = []
            regex = re.compile(pattern)

            for file_path in base.glob(file_pattern):
                if not file_path.is_file():
                    continue
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        for i, line in enumerate(f, 1):
                            if regex.search(line):
                                matches.append(f"{file_path}:{i}:{line.rstrip()}")
                except:
                    continue

            return "\n".join(matches[:100]) if matches else f"No matches for: {pattern}"
        except Exception as e:
            return f"Error: {e}"
