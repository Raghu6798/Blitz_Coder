"""BlitzCoder CLI entrypoint with lazy loading for fast command startup."""

from __future__ import annotations

import importlib
import os
import sys
import uuid
from typing import Any, Optional

import click
from rich.panel import Panel
from rich.prompt import Prompt

from blitzcoder.ui import (
    console,
    print_welcome_banner,
    show_error,
    show_info,
    show_success,
)

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "AgentState": ("blitzcoder.agent", "AgentState"),
    "hf": ("blitzcoder.agent", "hf"),
    "retrieve_and_enhance_context": (
        "blitzcoder.agent",
        "retrieve_and_enhance_context",
    ),
    "search_memories": ("blitzcoder.agent", "search_memories"),
    "semantic_graph": ("blitzcoder.agent", "semantic_graph"),
    "semantic_memory_store": ("blitzcoder.agent", "semantic_memory_store"),
    "update_memory": ("blitzcoder.agent", "update_memory"),
    "RetryingChatGoogleGenerativeAI": (
        "blitzcoder.llm",
        "RetryingChatGoogleGenerativeAI",
    ),
    "get_gemini_2_flash": ("blitzcoder.llm", "get_gemini_2_flash"),
    "get_gemini_model": ("blitzcoder.llm", "get_gemini_model"),
    "initialize_gemini_2_flash": ("blitzcoder.llm", "initialize_gemini_2_flash"),
    "send_error_logs_to_agent": ("blitzcoder.llm", "send_error_logs_to_agent"),
    "setup_api_keys": ("blitzcoder.llm", "setup_api_keys"),
    "validate_google_api_key": ("blitzcoder.llm", "validate_google_api_key"),
    "BASE_SYSTEM_PROMPT": ("blitzcoder.prompts", "BASE_SYSTEM_PROMPT"),
    "SYSTEM_PROMPT": ("blitzcoder.prompts", "SYSTEM_PROMPT"),
    "build_system_prompt": ("blitzcoder.prompts", "build_system_prompt"),
    "ResponseMetrics": ("blitzcoder.ui", "ResponseMetrics"),
    "build_agent_response_panel": ("blitzcoder.ui", "build_agent_response_panel"),
    "build_rich_tree": ("blitzcoder.ui", "build_rich_tree"),
    "build_shell_command_panel": ("blitzcoder.ui", "build_shell_command_panel"),
    "format_response_metrics": ("blitzcoder.ui", "format_response_metrics"),
    "print_agent_response": ("blitzcoder.ui", "print_agent_response"),
    "print_response_metrics": ("blitzcoder.ui", "print_response_metrics"),
    "print_shell_command": ("blitzcoder.ui", "print_shell_command"),
    "show_code": ("blitzcoder.ui", "show_code"),
    "agent_refactor_code": ("blitzcoder.tools", "agent_refactor_code"),
    "change_directory": ("blitzcoder.tools", "change_directory"),
    "create_or_delete_file": ("blitzcoder.tools", "create_or_delete_file"),
    "create_project_structure_at_path": (
        "blitzcoder.tools",
        "create_project_structure_at_path",
    ),
    "current_directory": ("blitzcoder.tools", "current_directory"),
    "error_detection": ("blitzcoder.tools", "error_detection"),
    "execute_python_code": ("blitzcoder.tools", "execute_python_code"),
    "explain_code": ("blitzcoder.tools", "explain_code"),
    "extract_content_within_a_file": (
        "blitzcoder.tools",
        "extract_content_within_a_file",
    ),
    "generate_architecture_plan": (
        "blitzcoder.tools",
        "generate_architecture_plan",
    ),
    "generate_file_content": ("blitzcoder.tools", "generate_file_content"),
    "generate_folder_creation_script": (
        "blitzcoder.tools",
        "generate_folder_creation_script",
    ),
    "generate_project_structure": (
        "blitzcoder.tools",
        "generate_project_structure",
    ),
    "get_all_tools": ("blitzcoder.tools", "get_all_tools"),
    "inspect_a_file": ("blitzcoder.tools", "inspect_a_file"),
    "look_for_directory": ("blitzcoder.tools", "look_for_directory"),
    "look_for_file_or_directory": (
        "blitzcoder.tools",
        "look_for_file_or_directory",
    ),
    "navigate_entire_codebase_given_path": (
        "blitzcoder.tools",
        "navigate_entire_codebase_given_path",
    ),
    "ps": ("blitzcoder.tools", "ps"),
    "refactoring_code": ("blitzcoder.tools", "refactoring_code"),
    "run_node_js_server": ("blitzcoder.tools", "run_node_js_server"),
    "run_persistent_shell": ("blitzcoder.tools", "run_persistent_shell"),
    "run_shell_commands": ("blitzcoder.tools", "run_shell_commands"),
    "run_uvicorn_and_capture_logs": (
        "blitzcoder.tools",
        "run_uvicorn_and_capture_logs",
    ),
    "scaffold_and_generate_files": (
        "blitzcoder.tools",
        "scaffold_and_generate_files",
    ),
    "validate_project_structure": (
        "blitzcoder.tools",
        "validate_project_structure",
    ),
    "windows_powershell_command": (
        "blitzcoder.tools",
        "windows_powershell_command",
    ),
    "write_code_to_file": ("blitzcoder.tools", "write_code_to_file"),
}

__all__ = [
    *_LAZY_EXPORTS.keys(),
    "chat",
    "cli",
    "console",
    "print_welcome_banner",
    "run_agent_with_memory",
    "search_memories_cli",
    "show_error",
    "show_info",
    "show_success",
]


def __getattr__(name: str) -> Any:
    if name == "tools":
        from blitzcoder.tools import get_all_tools

        value = get_all_tools()
        globals()[name] = value
        return value
    target = _LAZY_EXPORTS.get(name)
    if target is not None:
        mod_name, attr_name = target
        value = getattr(
            importlib.import_module(  # nosemgrep
                mod_name
            ),
            attr_name,
        )
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def run_agent_with_memory(
    query: str,
    user_id: str = "default",
    thread_id: Optional[str] = None,
    graph: Any = None,
) -> Any:
    """Lazy wrapper around `blitzcoder.agent.run_agent_with_memory`."""
    from blitzcoder.agent import run_agent_with_memory as _run

    return _run(query, user_id=user_id, thread_id=thread_id, graph=graph)


@click.group()
def cli() -> None:
    """BlitzCoder CLI - AI-Powered Dev Assistant"""


@cli.command()
@click.option("--google-api-key", help="Google API key for Gemini model")
def chat(google_api_key: Optional[str]) -> None:
    """Start interactive chat with BlitzCoder AI agent."""
    print_welcome_banner()

    with console.status("[cyan]Loading BlitzCoder AI runtime...[/cyan]"):
        from blitzcoder.agent import search_memories as _search_memories
        from blitzcoder.llm import setup_api_keys as _setup_api_keys
        from blitzcoder.llm import validate_google_api_key as _validate_key
        from blitzcoder.tools import ps as _ps

    if google_api_key:
        if not _validate_key(google_api_key):
            show_error("Invalid Google API key. Please try again.")
            sys.exit(1)
        os.environ["GOOGLE_API_KEY"] = google_api_key

    _setup_api_keys()

    user_id = str(uuid.uuid4())
    thread_id = str(uuid.uuid4())

    try:
        while True:
            console.rule("[bold orange1]Your query[/bold orange1]", style="orange1")
            try:
                query = Prompt.ask("[bold orange1]›[/bold orange1]", console=console)
            except (KeyboardInterrupt, EOFError):
                show_info("Exiting interactive agent loop.")
                break
            console.rule(style="orange1")
            cleaned_query = query.strip()
            if not cleaned_query:
                continue
            if cleaned_query.lower() in {"bye", "exit", "quit"}:
                show_info("Exiting interactive agent loop.")
                break
            if cleaned_query.startswith("search:"):
                _search_memories(user_id, cleaned_query[7:].strip())
                continue
            try:
                run_agent_with_memory(cleaned_query, user_id, thread_id)
            except Exception as e:
                show_error(f"Error while generating response: {e}")
    finally:
        _ps.close()


@cli.command()
@click.option("--user-id", default=None, help="User ID for memory search")
@click.option("--query", prompt="Search query", help="Query to search in memories")
@click.option("--google-api-key", help="Google API key for Gemini model")
def search_memories_cli(
    user_id: Optional[str], query: str, google_api_key: Optional[str]
) -> None:
    """Search your agent memories."""
    with console.status("[cyan]Loading BlitzCoder memory engine...[/cyan]"):
        from blitzcoder.agent import search_memories as _search_memories
        from blitzcoder.llm import initialize_gemini_2_flash as _init_gemini
        from blitzcoder.llm import validate_google_api_key as _validate_key

    if google_api_key:
        os.environ["GOOGLE_API_KEY"] = google_api_key
        try:
            _init_gemini(google_api_key)
            show_success("Gemini model initialized successfully!")
        except Exception as e:
            show_error(f"Failed to initialize Gemini model: {e}")
            sys.exit(1)
    elif not os.getenv("GOOGLE_API_KEY"):
        console.print(
            Panel.fit(
                "[bold orange1]🔑 Google API Key Required[/bold orange1]\n\n"
                "Please paste your API key below (input is hidden):",
                border_style="red",
            )
        )
        google_api_key = Prompt.ask(
            "🔑 [bold green]Paste your API key[/bold green]", password=True
        )
        if _validate_key(google_api_key):
            os.environ["GOOGLE_API_KEY"] = google_api_key
            try:
                _init_gemini(google_api_key)
                show_success("Gemini model initialized successfully!")
            except Exception as e:
                show_error(f"Failed to initialize Gemini model: {e}")
                sys.exit(1)
        else:
            show_error("Invalid API key. Please try again.")
            sys.exit(1)

    if not user_id:
        user_id = str(uuid.uuid4())
    _search_memories(user_id, query)


cli.add_command(search_memories_cli, name="search-memories")


if __name__ == "__main__":
    cli()
