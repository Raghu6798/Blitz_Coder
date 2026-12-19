"""Modular BlitzCoder LangChain tool registry."""

from __future__ import annotations

from typing import List

from blitzcoder.tools.execution import (
    error_detection,
    execute_python_code,
    ps,
    run_node_js_server,
    run_persistent_shell,
    run_shell_commands,
    run_uvicorn_and_capture_logs,
    windows_powershell_command,
)
from blitzcoder.tools.filesystem import (
    change_directory,
    create_or_delete_file,
    current_directory,
    extract_content_within_a_file,
    inspect_a_file,
    look_for_directory,
    look_for_file_or_directory,
    navigate_entire_codebase_given_path,
    refactoring_code,
    write_code_to_file,
)
from blitzcoder.tools.scaffolding import (
    agent_refactor_code,
    create_project_structure_at_path,
    explain_code,
    generate_architecture_plan,
    generate_file_content,
    generate_folder_creation_script,
    generate_project_structure,
    scaffold_and_generate_files,
    validate_project_structure,
)

BASE_TOOLS: List = [
    run_uvicorn_and_capture_logs,
    run_node_js_server,
    current_directory,
    change_directory,
    navigate_entire_codebase_given_path,
    extract_content_within_a_file,
    refactoring_code,
    explain_code,
    execute_python_code,
    error_detection,
    agent_refactor_code,
    run_shell_commands,
    run_persistent_shell,
    generate_project_structure,
    generate_architecture_plan,
    generate_folder_creation_script,
    generate_file_content,
    scaffold_and_generate_files,
    look_for_file_or_directory,
    create_or_delete_file,
    write_code_to_file,
    inspect_a_file,
    look_for_directory,
]


def get_all_tools() -> List:
    """Return the BlitzCoder tool list."""
    return list(BASE_TOOLS)


__all__ = [
    "BASE_TOOLS",
    "get_all_tools",
    "ps",
    "agent_refactor_code",
    "change_directory",
    "create_or_delete_file",
    "create_project_structure_at_path",
    "current_directory",
    "error_detection",
    "execute_python_code",
    "explain_code",
    "extract_content_within_a_file",
    "generate_architecture_plan",
    "generate_file_content",
    "generate_folder_creation_script",
    "generate_project_structure",
    "inspect_a_file",
    "look_for_directory",
    "look_for_file_or_directory",
    "navigate_entire_codebase_given_path",
    "refactoring_code",
    "run_node_js_server",
    "run_persistent_shell",
    "run_shell_commands",
    "run_uvicorn_and_capture_logs",
    "scaffold_and_generate_files",
    "validate_project_structure",
    "windows_powershell_command",
    "write_code_to_file",
]
