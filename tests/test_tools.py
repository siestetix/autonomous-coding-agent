"""
Unit & Security Test Suite for tools.py
Tests: Path traversal defense, symlink escapes, read_file slicing,
directory listing filtering, atomic write_file, and surgical patch_file.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
import subprocess

import tools


class TestPathResolutionSecurity(unittest.TestCase):
    """Verifies that _resolve_path strictly enforces the workspace perimeter."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace_path = Path(self.temp_dir.name).resolve()
        self.patch_workspace = patch("tools.WORKSPACE_DIR", self.workspace_path)
        self.patch_workspace.start()

    def tearDown(self):
        self.patch_workspace.stop()
        self.temp_dir.cleanup()

    def test_valid_relative_path(self):
        """Relative paths within workspace resolve properly."""
        target = self.workspace_path / "valid.txt"
        target.write_text("hello", encoding="utf-8")
        resolved = tools._resolve_path("valid.txt")
        self.assertEqual(resolved, target)

    def test_valid_nested_path(self):
        """Nested paths within workspace resolve properly."""
        sub = self.workspace_path / "sub" / "folder"
        sub.mkdir(parents=True)
        target = sub / "nested.py"
        target.write_text("print('test')", encoding="utf-8")
        resolved = tools._resolve_path("sub/folder/nested.py")
        self.assertEqual(resolved, target)

    def test_directory_traversal_dot_dot_rejected(self):
        """Attempting to escape using '..' raises PermissionError."""
        with self.assertRaises(PermissionError):
            tools._resolve_path("../outside.txt")

    def test_deep_directory_traversal_rejected(self):
        """Multiple '..' traversals are caught and rejected."""
        with self.assertRaises(PermissionError):
            tools._resolve_path("foo/bar/../../../../etc/passwd")

    def test_absolute_path_outside_rejected(self):
        """Absolute paths pointing outside the workspace raise PermissionError."""
        with self.assertRaises(PermissionError):
            tools._resolve_path("/etc/passwd")

    def test_prefix_collision_defense(self):
        """Paths sharing the same prefix but outside workspace are rejected."""
        fake_neighbor = self.workspace_path.parent / f"{self.workspace_path.name}-evil"
        fake_neighbor.mkdir(exist_ok=True)
        try:
            with self.assertRaises(PermissionError):
                tools._resolve_path(f"../{fake_neighbor.name}/secret.txt")
        finally:
            if fake_neighbor.exists():
                fake_neighbor.rmdir()

    def test_symlink_pointing_outside_rejected(self):
        """Symlinks pointing to targets outside workspace are detected and blocked."""
        outside_file = Path(self.temp_dir.name).parent / "outside_target.txt"
        outside_file.write_text("sensitive", encoding="utf-8")
        symlink_path = self.workspace_path / "leak_symlink"

        try:
            os.symlink(outside_file, symlink_path)
            with self.assertRaises(PermissionError):
                tools._resolve_path("leak_symlink")
        finally:
            if outside_file.exists():
                outside_file.unlink()

    def test_absolute_path_inside_workspace_allowed(self):
        """Absolute paths that reside inside WORKSPACE_DIR are permitted."""
        target = self.workspace_path / "inside.txt"
        target.write_text("ok", encoding="utf-8")
        # Passing string of full absolute path
        resolved = tools._resolve_path(str(target))
        self.assertEqual(resolved, target)

    def test_internal_symlink_allowed(self):
        """Symlinks pointing to another file inside the workspace are allowed."""
        real_file = self.workspace_path / "original.txt"
        real_file.write_text("hello", encoding="utf-8")
        symlink_file = self.workspace_path / "link.txt"

        os.symlink(real_file, symlink_file)
        resolved = tools._resolve_path("link.txt")
        self.assertEqual(resolved, real_file)


class TestReadFileTool(unittest.TestCase):
    """Verifies file reading, line numbers, line slices, and edge cases."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace_path = Path(self.temp_dir.name).resolve()
        self.patch_workspace = patch("tools.WORKSPACE_DIR", self.workspace_path)
        self.patch_workspace.start()

        # Create a sample multi-line file
        self.sample_file = self.workspace_path / "sample.txt"
        content = "\n".join(f"Line {i}" for i in range(1, 11))
        self.sample_file.write_text(content, encoding="utf-8")

    def tearDown(self):
        self.patch_workspace.stop()
        self.temp_dir.cleanup()

    def test_read_entire_file(self):
        """Reads full file with 1-indexed formatted line numbers."""
        output = tools.read_file("sample.txt")
        self.assertIn("--- File: sample.txt (Lines 1-10 of 10) ---", output)
        self.assertIn("   1 | Line 1", output)
        self.assertIn("  10 | Line 10", output)

    def test_read_line_slice(self):
        """Reads specific line range (e.g. lines 3 to 5)."""
        output = tools.read_file("sample.txt", start_line=3, end_line=5)
        self.assertIn("Lines 3-5 of 10", output)
        self.assertIn("   3 | Line 3", output)
        self.assertIn("   5 | Line 5", output)
        self.assertNotIn("   2 | Line 2", output)
        self.assertNotIn("   6 | Line 6", output)

    def test_start_line_exceeds_total(self):
        """start_line > total_lines returns a clean error string."""
        output = tools.read_file("sample.txt", start_line=15)
        self.assertTrue(output.startswith("Error: start_line (15) exceeds total lines (10)."))

    def test_missing_file_returns_error(self):
        """Non-existent file returns a clean FileNotFoundError message."""
        output = tools.read_file("does_not_exist.txt")
        self.assertIn("Error: File 'does_not_exist.txt' not found.", output)

    def test_reading_directory_returns_error(self):
        """Attempting to read a directory gives helpful directive."""
        sub = self.workspace_path / "subdir"
        sub.mkdir()
        output = tools.read_file("subdir")
        self.assertIn("Error: 'subdir' is a directory. Use list_directory instead.", output)

    def test_reading_binary_file(self):
        """Reading binary file gracefully returns decoding error message."""
        bin_file = self.workspace_path / "binary.bin"
        bin_file.write_bytes(b"\x80\x81\xFF\xFE\x00\x01")
        output = tools.read_file("binary.bin")
        self.assertIn("Error: Cannot read 'binary.bin' (binary or unsupported encoding).", output)

    def test_read_file_traversal_blocked(self):
        """Path traversal is blocked with Access denied error."""
        output = tools.read_file("../../etc/passwd")
        self.assertIn("Error: Access denied:", output)

    def test_end_line_clamping(self):
        """end_line exceeding total_lines is clamped to the last line."""
        output = tools.read_file("sample.txt", start_line=8, end_line=100)
        self.assertIn("Lines 8-10 of 10", output)
        self.assertIn("   8 | Line 8", output)
        self.assertIn("  10 | Line 10", output)

    def test_read_file_max_slice_truncation_without_end_line(self):
        """Files exceeding MAX_READ_LINES are capped to 100 lines when end_line is omitted."""
        big_file = self.workspace_path / "big_file.txt"
        big_file.write_text("\n".join(f"Row {i}" for i in range(1, 251)), encoding="utf-8")

        output = tools.read_file("big_file.txt")
        self.assertIn("--- File: big_file.txt (Lines 1-100 of 250) [Truncated: 100 line limit] ---", output)
        self.assertIn("   1 | Row 1", output)
        self.assertIn(" 100 | Row 100", output)
        self.assertNotIn(" 101 | Row 101", output)

    def test_read_file_max_slice_truncation_with_large_range(self):
        """Explicit ranges exceeding MAX_READ_LINES are clamped to 100 lines."""
        big_file = self.workspace_path / "big_file.txt"
        big_file.write_text("\n".join(f"Row {i}" for i in range(1, 251)), encoding="utf-8")

        output = tools.read_file("big_file.txt", start_line=50, end_line=200)
        self.assertIn("--- File: big_file.txt (Lines 50-149 of 250) [Truncated: 100 line limit] ---", output)
        self.assertIn("  50 | Row 50", output)
        self.assertIn(" 149 | Row 149", output)
        self.assertNotIn(" 150 | Row 150", output)

    def test_read_file_range_within_limit_on_large_file(self):
        """Reading a range < MAX_READ_LINES on a large file succeeds without truncation flag."""
        big_file = self.workspace_path / "big_file.txt"
        big_file.write_text("\n".join(f"Row {i}" for i in range(1, 251)), encoding="utf-8")

        output = tools.read_file("big_file.txt", start_line=120, end_line=150)
        self.assertIn("--- File: big_file.txt (Lines 120-150 of 250) ---", output)
        self.assertNotIn("Truncated", output)
        self.assertIn(" 120 | Row 120", output)
        self.assertIn(" 150 | Row 150", output)
        self.assertNotIn(" 119 | Row 119", output)
        self.assertNotIn(" 151 | Row 151", output)

    def test_read_file_exact_limit_boundary(self):
        """Reading exactly 100 lines is permitted without triggering the truncation flag."""
        big_file = self.workspace_path / "big_file.txt"
        big_file.write_text("\n".join(f"Row {i}" for i in range(1, 251)), encoding="utf-8")

        output = tools.read_file("big_file.txt", start_line=101, end_line=200)
        self.assertIn("--- File: big_file.txt (Lines 101-200 of 250) ---", output)
        self.assertNotIn("Truncated", output)
        self.assertIn(" 101 | Row 101", output)
        self.assertIn(" 200 | Row 200", output)
        self.assertNotIn(" 100 | Row 100", output)
        self.assertNotIn(" 201 | Row 201", output)

    def test_utf8_encoding_preserved(self):
        """Multi-byte UTF-8 characters (emojis, accents) read accurately."""
        utf8_file = self.workspace_path / "utf8.txt"
        utf8_file.write_text("Hola mundo! 🚀 Configuración", encoding="utf-8")
        output = tools.read_file("utf8.txt")
        self.assertIn("Hola mundo! 🚀 Configuración", output)

    def test_read_file_approval_requirements(self):
        """Validates Tier 1 vs Tier 2 dynamic approval logic for read_file."""
        read_tool = tools.TOOL_REGISTRY["read_file"]

        # Regular files -> Auto-approved (Tier 1)
        self.assertFalse(read_tool.is_approval_required({"path": "sample.txt"}))
        self.assertFalse(read_tool.is_approval_required({"path": "src/main.py"}))

        # Context instructions & personas -> Approval required (Tier 2)
        context_dir = self.workspace_path / "context"
        context_dir.mkdir()
        (context_dir / "project_memory.md").write_text("mem", encoding="utf-8")
        (context_dir / "shared.md").write_text("shared", encoding="utf-8")
        (context_dir / "python_tutor.md").write_text("tutor", encoding="utf-8")

        for fname in ["context/project_memory.md", "context/shared.md", "context/python_tutor.md", "project_memory.md"]:
            self.assertTrue(read_tool.is_approval_required({"path": fname}))

        # Logs -> Approval required (Tier 2)
        self.assertTrue(read_tool.is_approval_required({"path": "agent.log"}))
        self.assertTrue(read_tool.is_approval_required({"path": "debug.log"}))

        # Historical journal -> Approval required (Tier 2)
        journal_dir = self.workspace_path / "context" / "journal"
        journal_dir.mkdir(parents=True)
        (journal_dir / "session_old.md").write_text("old", encoding="utf-8")
        self.assertTrue(read_tool.is_approval_required({"path": "context/journal/session_old.md"}))

        # Git internals -> Approval required (Tier 2)
        self.assertTrue(read_tool.is_approval_required({"path": ".git/config"}))


class TestListDirectoryTool(unittest.TestCase):
    """Verifies directory listing, filtering, and safety checks."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace_path = Path(self.temp_dir.name).resolve()
        self.patch_workspace = patch("tools.WORKSPACE_DIR", self.workspace_path)
        self.patch_workspace.start()

        # Seed workspace files and folders
        (self.workspace_path / "alpha.txt").write_text("sample content", encoding="utf-8")
        (self.workspace_path / "beta_dir").mkdir()
        # Seed ignored folders
        (self.workspace_path / ".git").mkdir()
        (self.workspace_path / "__pycache__").mkdir()

    def tearDown(self):
        self.patch_workspace.stop()
        self.temp_dir.cleanup()

    def test_list_directory_filters_noise(self):
        """Lists directory contents while filtering .git and __pycache__."""
        output = tools.list_directory(".")
        self.assertIn("[FILE] alpha.txt", output)
        self.assertIn("[DIR]  beta_dir/", output)
        self.assertNotIn(".git", output)
        self.assertNotIn("__pycache__", output)

    def test_list_directory_on_file_returns_error(self):
        """Passing a file to list_directory suggests read_file."""
        output = tools.list_directory("alpha.txt")
        self.assertIn("Error: 'alpha.txt' is a file. Use read_file instead.", output)

    def test_list_directory_non_existent(self):
        """Non-existent directory returns error message."""
        output = tools.list_directory("missing_dir")
        self.assertIn("Error: Directory 'missing_dir' not found.", output)

    def test_list_directory_traversal_blocked(self):
        """Directory traversal via list_directory is blocked."""
        output = tools.list_directory("../..")
        self.assertIn("Error: Access denied:", output)

    def test_list_subdirectory(self):
        """Listing a subfolder displays its specific contents."""
        sub = self.workspace_path / "nested_dir"
        sub.mkdir()
        (sub / "child.txt").write_text("child content", encoding="utf-8")

        output = tools.list_directory("nested_dir")
        self.assertIn("--- Directory: nested_dir", output)
        self.assertIn("[FILE] child.txt", output)


class TestWriteFileTool(unittest.TestCase):
    """Verifies atomic file writing, directory auto-creation, and safety boundaries."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace_path = Path(self.temp_dir.name).resolve()
        self.patch_workspace = patch("tools.WORKSPACE_DIR", self.workspace_path)
        self.patch_workspace.start()

    def tearDown(self):
        self.patch_workspace.stop()
        self.temp_dir.cleanup()

    def test_write_new_file(self):
        """Creates a new file with exact content and UTF-8 encoding."""
        result = tools.write_file("new_file.txt", "Hello, World! 🚀")
        self.assertIn("Successfully wrote", result)

        target = self.workspace_path / "new_file.txt"
        self.assertTrue(target.exists())
        self.assertEqual(target.read_text(encoding="utf-8"), "Hello, World! 🚀")

    def test_write_overwrites_existing_file(self):
        """Atomically replaces content of an existing file."""
        target = self.workspace_path / "existing.txt"
        target.write_text("Old content", encoding="utf-8")

        result = tools.write_file("existing.txt", "New content")
        self.assertIn("Successfully wrote", result)
        self.assertEqual(target.read_text(encoding="utf-8"), "New content")

    def test_write_creates_parent_directories(self):
        """Automatically creates nested parent directories if they don't exist."""
        result = tools.write_file("nested/sub/folder/file.py", "print('hello')")
        self.assertIn("Successfully wrote", result)

        target = self.workspace_path / "nested" / "sub" / "folder" / "file.py"
        self.assertTrue(target.exists())
        self.assertEqual(target.read_text(encoding="utf-8"), "print('hello')")

    def test_write_traversal_blocked(self):
        """Rejects paths that escape the workspace boundary."""
        result = tools.write_file("../../escape.txt", "malicious payload")
        self.assertIn("Error: Access denied:", result)

    def test_write_to_existing_directory_fails(self):
        """Attempting to write a file over an existing folder returns a clean error."""
        sub = self.workspace_path / "some_dir"
        sub.mkdir()
        result = tools.write_file("some_dir", "content")
        self.assertIn("is a directory", result)


class TestPatchFileTool(unittest.TestCase):
    """Verifies surgical search-and-replace, uniqueness enforcement, and safety."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace_path = Path(self.temp_dir.name).resolve()
        self.patch_workspace = patch("tools.WORKSPACE_DIR", self.workspace_path)
        self.patch_workspace.start()

        # Seed a multi-line test file
        self.sample = self.workspace_path / "service.py"
        self.sample.write_text(
            "def connect():\n"
            "    timeout = 10\n"
            "    port = 8080\n"
            "    return True\n",
            encoding="utf-8"
        )

    def tearDown(self):
        self.patch_workspace.stop()
        self.temp_dir.cleanup()

    def test_patch_success(self):
        """Replaces a unique block of lines accurately."""
        result = tools.patch_file(
            "service.py",
            search_block="    timeout = 10\n    port = 8080",
            replace_block="    timeout = 30\n    port = 9000"
        )
        self.assertIn("Successfully patched", result)
        content = self.sample.read_text(encoding="utf-8")
        self.assertIn("timeout = 30", content)
        self.assertIn("port = 9000", content)
        self.assertNotIn("timeout = 10", content)

    def test_patch_missing_search_block_fails(self):
        """Fails cleanly when search_block does not exist in the file."""
        result = tools.patch_file(
            "service.py",
            search_block="non_existent_code = True",
            replace_block="whatever = False"
        )
        self.assertIn("Error: search_block not found", result)

    def test_patch_ambiguous_block_fails(self):
        """Fails when search_block matches multiple times in the file."""
        dup_file = self.workspace_path / "dup.txt"
        dup_file.write_text("repeat\nrepeat\nrepeat\n", encoding="utf-8")

        result = tools.patch_file("dup.txt", search_block="repeat", replace_block="changed")
        self.assertIn("Error: search_block is ambiguous", result)
        self.assertIn("matches 3 times", result)

    def test_patch_empty_search_block_fails(self):
        """Empty search_block is immediately rejected."""
        result = tools.patch_file("service.py", search_block="", replace_block="abc")
        self.assertIn("Error: search_block cannot be empty.", result)

    def test_patch_missing_file_fails(self):
        """Patching a non-existent file returns error."""
        result = tools.patch_file("ghost.py", search_block="a", replace_block="b")
        self.assertIn("does not exist", result)

    def test_patch_traversal_blocked(self):
        """Directory traversal in patch_file is blocked."""
        result = tools.patch_file("../../etc/hosts", search_block="a", replace_block="b")
        self.assertIn("Error: Access denied:", result)


class TestToolRegistryAndSchemas(unittest.TestCase):
    """Verifies metadata, tiers, and Gemini schema formats."""

    def test_registry_contains_all_tools(self):
        """Registry registers all required tools."""
        expected = {"read_file", "list_directory", "write_file", "patch_file", "execute_python_code"}
        self.assertTrue(expected.issubset(set(tools.TOOL_REGISTRY.keys())))

    def test_tier_policies(self):
        """Tier 1 tools must be auto-approved; Tier 2 must require approval."""
        self.assertFalse(tools.TOOL_REGISTRY["read_file"].is_approval_required({"path": "sample.txt"}))
        self.assertTrue(tools.TOOL_REGISTRY["read_file"].is_approval_required({"path": "agent.log"}))
        self.assertFalse(tools.TOOL_REGISTRY["list_directory"].is_approval_required({}))
        self.assertTrue(tools.TOOL_REGISTRY["write_file"].is_approval_required({}))
        self.assertTrue(tools.TOOL_REGISTRY["patch_file"].is_approval_required({}))
        self.assertTrue(tools.TOOL_REGISTRY["execute_python_code"].is_approval_required({}))

    def test_get_tool_schemas_gemini_format(self):
        """Bundled schemas match the Google GenAI function declaration format."""
        schemas = tools.get_tool_schemas()
        self.assertIsInstance(schemas, list)
        self.assertEqual(len(schemas), len(tools.TOOL_REGISTRY))

        for entry in schemas:
            self.assertEqual(entry["type"], "function")
            self.assertIn("name", entry)
            self.assertIn("description", entry)
            self.assertIn("parameters", entry)


class TestExecutePythonCode(unittest.TestCase):
    """Verifies gVisor sandbox invocation wrapper and error directives."""

    @patch("subprocess.run")
    def test_execute_success(self, mock_run):
        """Successful execution returns stdout."""
        mock_run.return_value = MagicMock(returncode=0, stdout="42\n", stderr="")
        result = tools.execute_python_code("print(42)")
        self.assertEqual(result, "42\n")

    @patch("subprocess.run")
    def test_execute_failure_includes_system_directive(self, mock_run):
        """Runtime error returns stderr along with the self-healing directive."""
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="ZeroDivisionError: division by zero")
        result = tools.execute_python_code("1 / 0")
        self.assertIn("ZeroDivisionError", result)
        self.assertIn("SYSTEM DIRECTIVE: Analyze the traceback", result)

    @patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="podman", timeout=10))
    def test_execute_timeout(self, mock_run):
        """TimeoutExpired returns clean timeout error."""
        result = tools.execute_python_code("while True: pass")
        self.assertEqual(result, "Error: Execution timed out.")


class TestCircuitBreakerAndIntentGuardrails(unittest.TestCase):
    """Verifies mandatory intent schemas, handler signatures, and CircuitBreaker logic."""

    def test_schemas_require_intent(self):
        """Action and read schemas must declare intent as a required parameter."""
        schemas_by_name = {s["name"]: s for s in tools.get_tool_schemas()}

        for tool_name in ["read_file", "write_file", "patch_file", "execute_python_code"]:
            schema = schemas_by_name[tool_name]
            properties = schema["parameters"]["properties"]
            required = schema["parameters"].get("required", [])

            self.assertIn("intent", properties, f"{tool_name} missing 'intent' in properties")
            self.assertIn("intent", required, f"{tool_name} missing 'intent' in required")

    def test_circuit_breaker_read_budget_escalation(self):
        """First 2 reads are free; 3rd read triggers escalation."""
        cb = tools.CircuitBreaker(max_free_reads=2)

        # 1st read: free
        escalate, reason = cb.should_escalate_read("read_file")
        self.assertFalse(escalate)
        self.assertIsNone(reason)
        cb.record_execution("read_file")

        # 2nd read: free
        escalate, reason = cb.should_escalate_read("read_file")
        self.assertFalse(escalate)
        self.assertIsNone(reason)
        cb.record_execution("read_file")

        # 3rd read: escalated!
        escalate, reason = cb.should_escalate_read("read_file")
        self.assertTrue(escalate)
        self.assertIn("Read budget threshold exceeded", reason)

    def test_circuit_breaker_reset_clears_budget(self):
        """reset() resets reads_this_turn back to 0."""
        cb = tools.CircuitBreaker(max_free_reads=2)
        cb.record_execution("read_file")
        cb.record_execution("read_file")
        self.assertEqual(cb.reads_this_turn, 2)

        cb.reset()
        self.assertEqual(cb.reads_this_turn, 0)
        escalate, _ = cb.should_escalate_read("read_file")
        self.assertFalse(escalate)

    def test_circuit_breaker_identical_loop_detection(self):
        """Identical consecutive tool calls trip loop detection."""
        cb = tools.CircuitBreaker(max_identical_repeats=2)

        args1 = {"path": "main.py", "intent": "inspect"}
        is_loop, _ = cb.detect_identical_call_loop("read_file", args1)
        self.assertFalse(is_loop)

        # Same path, even with different intent -> identical functional call trips
        args2 = {"path": "main.py", "intent": "inspect again"}
        is_loop, reason = cb.detect_identical_call_loop("read_file", args2)
        self.assertTrue(is_loop)
        self.assertIn("Identical call to 'read_file' repeated", reason)

    def test_circuit_breaker_different_calls_do_not_trip_loop(self):
        """Different arguments do not trip loop detection."""
        cb = tools.CircuitBreaker(max_identical_repeats=2)

        is_loop, _ = cb.detect_identical_call_loop("read_file", {"path": "file1.py"})
        self.assertFalse(is_loop)

        is_loop, _ = cb.detect_identical_call_loop("read_file", {"path": "file2.py"})
        self.assertFalse(is_loop)


class TestToolExecution(unittest.TestCase):
    """Verifies Tool.execute() argument validation and TypeError recovery."""

    def test_execute_valid_args_calls_handler(self):
        """Valid keyword arguments delegate to the underlying handler."""
        tool = tools.Tool(
            name="greet",
            schema={},
            handler=lambda name, intent="": f"Hello {name} ({intent})",
        )
        result = tool.execute({"name": "Alice", "intent": "say hi"})
        self.assertEqual(result, "Hello Alice (say hi)")

    def test_execute_none_args_defaults_to_empty_dict(self):
        """None args defaults to {} for handlers with optional/no parameters."""
        tool = tools.Tool(
            name="list_items",
            schema={},
            handler=lambda path=".": f"Listed {path}",
        )
        self.assertEqual(tool.execute(None), "Listed .")

    def test_execute_missing_required_arg_returns_error(self):
        """Missing required parameter catches TypeError and returns recoverable error."""
        def _needs_path(path: str) -> str:
            return path

        tool = tools.Tool(name="read_file", schema={}, handler=_needs_path)
        result = tool.execute({})
        self.assertIn("Error executing tool 'read_file': invalid arguments", result)

    def test_execute_unexpected_keyword_arg_returns_error(self):
        """Unexpected keyword argument catches TypeError and returns recoverable error."""
        def _strict_handler(path: str) -> str:
            return path

        tool = tools.Tool(name="read_file", schema={}, handler=_strict_handler)
        result = tool.execute({"path": "main.py", "unexpected": True})
        self.assertIn("Error executing tool 'read_file': invalid arguments", result)

    def test_execute_non_dict_args_returns_error(self):
        """Non-dict arguments return an explicit type error instead of crashing."""
        tool = tools.Tool(name="read_file", schema={}, handler=lambda path=".": path)
        result = tool.execute(["not", "a", "dict"])  # type: ignore[arg-type]
        self.assertIn("expected dict, got list", result)


if __name__ == "__main__":
    unittest.main()
