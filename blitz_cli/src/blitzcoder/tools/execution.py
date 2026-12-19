"""Cross-platform shell, process, server, and sandbox execution tools."""

from __future__ import annotations

import json
import os
import sys
import traceback
from typing import List, Optional

from blitzcoder.llm import send_error_logs_to_agent
from blitzcoder.platform_utils import (
    PersistentShell,
    normalize_path,
    resolve_uvicorn_command,
    run_streaming_command,
)
from blitzcoder.ui import console, log_stream_line, show_error, show_info, show_success
from langchain_core.tools import tool
from rich.panel import Panel

ps = PersistentShell()


@tool
def run_persistent_shell(command: str, timeout: int = 30) -> str:
    """
    Run a command in a persistent local shell session (PowerShell on Windows,
    bash/zsh/sh on macOS and Linux) preserving working directory and environment state.
    """
    return ps.run_command(command, timeout=timeout)


@tool
def windows_powershell_command(command: str) -> str:
    """
    Deprecated alias for `run_persistent_shell` kept for backward compatibility.
    Executes a command in the host OS persistent shell session.
    """
    return ps.run_command(command)


@tool
def execute_python_code(path: str, timeout: int = 30) -> str:
    """Execute a Python file using the active Python interpreter and return combined output."""
    target = normalize_path(path)
    try:
        show_info(f"Executing Python file: {target}")
        logs, _, timed_out = run_streaming_command(
            [sys.executable, target],
            shell=False,
            timeout=timeout,
            on_line=log_stream_line,
        )
        if timed_out:
            logs.append(f"\nExecution timed out after {timeout}s.")
        show_info(f"Execution of {target} completed.")
        return "".join(logs)
    except Exception as e:
        show_error(f"Exception occurred while executing {target}: {e}")
        return f"Exception occurred while executing {target}: {e}"


@tool
def run_uvicorn_and_capture_logs(
    app_path: str = "main:app",
    host: str = "127.0.0.1",
    port: int = 8000,
    reload: bool = True,
    max_lines: int = 100,
) -> List[str]:
    """Run a Uvicorn server for a FastAPI app and capture its logs."""
    uvicorn_cmd = resolve_uvicorn_command(app_path, host, port, reload)
    show_info(f"Running command: {' '.join(uvicorn_cmd)}")
    logs, _, _ = run_streaming_command(
        uvicorn_cmd,
        shell=False,
        timeout=15,
        max_lines=max_lines,
        on_line=log_stream_line,
    )
    show_info("Uvicorn process terminated.")
    return logs


@tool
def run_node_js_server(
    cmd: str, cwd: Optional[str] = None, max_lines: int = 100
) -> List[str]:
    """Run a Node.js server command in a subprocess, capture logs, and analyze errors."""
    target_cwd = normalize_path(cwd) if cwd else os.getcwd()
    show_info(f"Running command: {cmd} in {target_cwd}")
    logs, _, _ = run_streaming_command(
        cmd,
        shell=True,
        cwd=target_cwd,
        timeout=15,
        max_lines=max_lines,
        on_line=log_stream_line,
    )

    show_info("\n--- Sending ALL output logs to CodeAgent ---")
    send_error_logs_to_agent(logs)

    error_logs = [line for line in logs if "ERROR" in line or "Traceback" in line]
    if error_logs:
        show_info("\n--- Sending only ERROR logs to CodeAgent ---")
        send_error_logs_to_agent(error_logs)
    else:
        show_info("\nNo error logs found in output.")

    return logs


@tool
def run_shell_commands(
    command: str, cwd: Optional[str] = None, timeout: int = 60
) -> str:
    """Execute a host OS shell command and return captured output without printing it."""
    target_cwd = normalize_path(cwd) if cwd else os.getcwd()
    try:
        logs, _, timed_out = run_streaming_command(
            command,
            shell=True,
            cwd=target_cwd,
            timeout=timeout,
        )
        if timed_out:
            logs.append(f"\nCommand timed out after {timeout}s.")
        return "".join(logs)
    except Exception as e:
        show_error(f"Exception occurred while running shell command '{command}': {e}")
        return f"Exception occurred while running shell command '{command}': {e}"


@tool
def error_detection(error: str, path: str) -> str:
    """Log an error message/traceback for a file and return a formatted response."""
    show_error(f"Error detected in {path}: {error}")
    return f"Error detected in {path}:\n{error}"
