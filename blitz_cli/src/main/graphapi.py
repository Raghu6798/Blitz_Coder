"""BlitzCoder LangGraph compatibility module backed by modular blitzcoder packages."""

from __future__ import annotations

import uuid

from blitzcoder.agent import (
    AgentState,
    build_semantic_graph,
    hf,
    retrieve_and_enhance_context,
    run_agent_with_memory,
    search_memories,
    semantic_memory_store,
    update_memory,
)
from blitzcoder.llm import (
    get_gemini_2_flash,
    get_gemini_model,
    send_error_logs_to_agent,
)
from blitzcoder.prompts import BASE_SYSTEM_PROMPT, SYSTEM_PROMPT, build_system_prompt
from blitzcoder.tools import (
    agent_refactor_code,
    change_directory,
    create_or_delete_file,
    create_project_structure_at_path,
    current_directory,
    error_detection,
    execute_python_code,
    explain_code,
    extract_content_within_a_file,
    generate_architecture_plan,
    generate_file_content,
    generate_folder_creation_script,
    generate_project_structure,
    get_all_tools,
    inspect_a_file,
    look_for_directory,
    look_for_file_or_directory,
    navigate_entire_codebase_given_path,
    ps,
    refactoring_code,
    run_node_js_server,
    run_persistent_shell,
    run_shell_commands,
    run_uvicorn_and_capture_logs,
    scaffold_and_generate_files,
    write_code_to_file,
)
from blitzcoder.ui import (
    ResponseMetrics,
    build_agent_response_panel,
    build_rich_tree,
    console,
    format_response_metrics,
    print_agent_response,
    print_response_metrics,
    print_welcome_banner,
    show_code,
    show_error,
    show_info,
    show_success,
)

tools = get_all_tools()
semantic_graph = build_semantic_graph(tools=tools)

__all__ = [
    "AgentState",
    "BASE_SYSTEM_PROMPT",
    "SYSTEM_PROMPT",
    "ResponseMetrics",
    "agent_refactor_code",
    "build_agent_response_panel",
    "build_rich_tree",
    "build_semantic_graph",
    "build_system_prompt",
    "change_directory",
    "console",
    "create_or_delete_file",
    "create_project_structure_at_path",
    "current_directory",
    "error_detection",
    "execute_python_code",
    "explain_code",
    "extract_content_within_a_file",
    "format_response_metrics",
    "generate_architecture_plan",
    "generate_file_content",
    "generate_folder_creation_script",
    "generate_project_structure",
    "get_all_tools",
    "get_gemini_2_flash",
    "get_gemini_model",
    "hf",
    "inspect_a_file",
    "look_for_directory",
    "look_for_file_or_directory",
    "navigate_entire_codebase_given_path",
    "print_agent_response",
    "print_response_metrics",
    "print_welcome_banner",
    "ps",
    "refactoring_code",
    "retrieve_and_enhance_context",
    "run_agent_with_memory",
    "run_node_js_server",
    "run_persistent_shell",
    "run_shell_commands",
    "run_uvicorn_and_capture_logs",
    "scaffold_and_generate_files",
    "search_memories",
    "semantic_graph",
    "semantic_memory_store",
    "send_error_logs_to_agent",
    "show_code",
    "show_error",
    "show_info",
    "show_success",
    "tools",
    "update_memory",
    "write_code_to_file",
]


if __name__ == "__main__":
    print_welcome_banner()
    user_id = str(uuid.uuid4())
    thread_id = str(uuid.uuid4())
    try:
        while True:
            query = input("\nEnter your query : ")
            if query.lower() in {"bye", "exit"}:
                show_info("Exiting interactive agent loop.")
                break
            if query.startswith("search:"):
                search_memories(user_id, query[7:].strip())
                continue
            run_agent_with_memory(query, user_id, thread_id, graph=semantic_graph)
    finally:
        ps.close()
