"""Cross-platform filesystem and directory tools for BlitzCoder."""

from __future__ import annotations

import os
import re
from typing import List

from langchain_core.tools import tool
from rich.tree import Tree

from blitzcoder.platform_utils import normalize_path, safe_relpath
from blitzcoder.ui import console, show_error, show_info


@tool
def inspect_a_file(path: str) -> str:
    """
    Reads and returns the content of the file at the given path as a string.

    Args:
        path (str): The path to the file to inspect.

    Returns:
        str: The content of the file, or an error message if the file cannot be read.
    """
    target = normalize_path(path)
    try:
        with open(target, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return f"Error: File not found: {target}"
    except UnicodeDecodeError:
        return f"Error: Could not decode file (not UTF-8): {target}"
    except Exception as e:
        return f"Error reading file {target}: {e}"


@tool
def write_code_to_file(path: str, code: str) -> str:
    """
    Write the provided code string to the specified file path, creating parent directories if needed.
    For Python files with top-level functions/classes and no existing __main__ guard, appends one.
    """
    target = normalize_path(path)
    display_path = safe_relpath(target)
    try:
        final_code = code.rstrip()
        if target.endswith(".py") and "__main__" not in code:
            class_names = re.findall(r"^class\s+(\w+)\s*(?:\(|:)", code, re.MULTILINE)
            func_names = re.findall(r"^def\s+(\w+)\s*\(", code, re.MULTILINE)
            if class_names or func_names:
                main_block = '\n\nif __name__ == "__main__":\n'
                method_matches = re.findall(r"^\s+def\s+(\w+)\s*\(", code, re.MULTILINE)
                for cname in class_names:
                    main_block += f"    obj = {cname}()\n"
                    for method_name in method_matches:
                        if method_name != "__init__":
                            main_block += f"    obj.{method_name}()\n"
                for fname in func_names:
                    main_block += f"    {fname}()\n"
                final_code += main_block

        parent_dir = os.path.dirname(target)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(final_code + "\n")
        show_info(f"Wrote code to file: {display_path}")
        return f"Successfully wrote code to {display_path}\n"
    except Exception as e:
        show_error(f"Error writing code to {display_path}: {e}")
        return f"Error writing code to {display_path}: {e}"


@tool
def refactoring_code(refactored_code: str, error_file_path: str) -> str:
    """Overwrite the specified file with the provided refactored code."""
    target = normalize_path(error_file_path)
    try:
        show_info(f"Writing refactored code to {target}")
        parent_dir = os.path.dirname(target)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        with open(target, "w", encoding="utf-8") as file:
            file.write(refactored_code)
        show_info(f"Successfully wrote refactored code to {target}")
        return f"Successfully wrote refactored code to {target}"
    except Exception as e:
        show_error(f"Error writing to {target}: {e}")
        return f"Error writing to {target}: {e}"


@tool
def extract_content_within_a_file(path: str) -> str:
    """Extract and return the UTF-8 content of a file at the specified path."""
    target = normalize_path(path)
    display_path = safe_relpath(target)
    try:
        show_info(f"Extracting content from file: {display_path}")
        with open(target, "r", encoding="utf-8") as f:
            content = f.read()
        show_info(f"Successfully extracted content from {display_path}")
        return content
    except FileNotFoundError:
        show_error(f"File not found: {display_path}")
        return f"Error: File not found: {display_path}"
    except UnicodeDecodeError:
        show_error(f"Could not decode file (not UTF-8): {display_path}")
        return f"Error: Could not decode file (not UTF-8): {display_path}"
    except Exception as e:
        show_error(f"Error reading file {display_path}: {e}")
        return f"Error reading file {display_path}: {e}"


@tool
def navigate_entire_codebase_given_path(path: str) -> List[str]:
    """
    Recursively navigate and render files/directories in the given path using a Rich Tree view,
    skipping cache and hidden files/folders.
    """
    resolved = normalize_path(path)
    skip_dirs = {"__pycache__", ".git", ".venv", ".cache", "node_modules"}
    skip_files = {".DS_Store", "Thumbs.db"}
    skip_exts = {".pyc", ".pyo"}
    file_list: List[str] = []

    base_name = os.path.basename(os.path.abspath(resolved)) or resolved
    tree = Tree(f"📁 [bold blue]{base_name}[/bold blue]")

    def add_nodes(current_path: str, branch: Tree) -> None:
        try:
            for entry in sorted(os.listdir(current_path)):
                full_path = os.path.join(current_path, entry)
                if os.path.isdir(full_path):
                    if entry in skip_dirs or entry.startswith("."):
                        continue
                    sub_branch = branch.add(f"📁 [bold]{entry}[/bold]")
                    add_nodes(full_path, sub_branch)
                else:
                    if (
                        entry in skip_files
                        or entry.startswith(".")
                        or any(entry.endswith(ext) for ext in skip_exts)
                    ):
                        continue
                    icon = "🐍" if entry.endswith(".py") else "📄"
                    branch.add(f"{icon} [green]{entry}[/green]")
        except Exception as e:
            branch.add(f"[red]Error reading {current_path}: {e}[/red]")

    add_nodes(resolved, tree)
    console.print(tree)

    for root, dirs, files in os.walk(resolved):
        dirs[:] = sorted(
            d for d in dirs if d not in skip_dirs and not d.startswith(".")
        )
        for name in dirs:
            file_list.append(safe_relpath(os.path.join(root, name), resolved))
        for name in sorted(files):
            if (
                name not in skip_files
                and not name.startswith(".")
                and not any(name.endswith(ext) for ext in skip_exts)
            ):
                file_list.append(safe_relpath(os.path.join(root, name), resolved))
    return file_list


@tool
def look_for_directory(path: str):
    """List all directories within the given path."""
    target = normalize_path(path)
    try:
        return [
            name
            for name in sorted(os.listdir(target))
            if os.path.isdir(os.path.join(target, name))
        ]
    except Exception as e:
        return f"Error: {e}"


@tool
def current_directory() -> str:
    """Get the current working directory path."""
    cwd = os.getcwd()
    show_info(f"Current directory: {cwd}")
    return cwd


@tool
def change_directory(path: str) -> str:
    """Change the current working directory to the specified path."""
    target = normalize_path(path)
    try:
        os.chdir(target)
        new_cwd = os.getcwd()
        show_info(f"Changed directory to: {new_cwd}")
        return new_cwd
    except Exception as e:
        show_error(f"Failed to change directory to {target}: {e}")
        return f"Error: {e}"


@tool
def look_for_file_or_directory(name: str, root_path: str = ".") -> str:
    """
    Recursively search for a file or directory by name from root_path and return matching relative paths,
    excluding {'.git', '__pycache__', 'node_modules', '.venv', '.gitignore'}.
    """
    resolved_root = normalize_path(root_path)
    exclude = {".git", "__pycache__", "node_modules", ".venv", ".gitignore"}
    matches: List[str] = []
    show_info(f"Searching for '{name}' in '{resolved_root}'...")
    for root, dirs, files in os.walk(resolved_root):
        dirs[:] = [d for d in dirs if d not in exclude]
        for d in dirs:
            if d == name:
                rel_path = safe_relpath(os.path.join(root, d), resolved_root)
                show_info(f"Found directory: {rel_path}")
                matches.append(rel_path)
        for f in files:
            if f == name and f not in exclude:
                rel_path = safe_relpath(os.path.join(root, f), resolved_root)
                show_info(f"Found file: {rel_path}")
                matches.append(rel_path)
    if matches:
        return "\n".join(matches)
    return f'No matches found for "{name}" in "{resolved_root}".'


@tool
def create_or_delete_file(path: str) -> str:
    """Create an empty file at path if it does not exist, or delete it if it exists."""
    target = normalize_path(path)
    display_path = safe_relpath(target)
    try:
        if os.path.exists(target):
            os.remove(target)
            show_info(f"Deleted file: {display_path}")
            return f"Deleted file: {display_path}"

        parent_dir = os.path.dirname(target)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        with open(target, "w", encoding="utf-8"):
            pass
        show_info(f"Created empty file: {display_path}")
        return f"Created empty file: {display_path}"
    except Exception as e:
        show_error(f"Error in create_or_delete_file for {display_path}: {e}")
        return f"Error in create_or_delete_file for {display_path}: {e}"
