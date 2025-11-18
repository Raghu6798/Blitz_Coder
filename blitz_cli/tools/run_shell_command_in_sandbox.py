
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.syntax import Syntax

import traceback
import json

from langchain_core.tools import tool
from dotenv import load_dotenv
from loguru import logger
from e2b_code_interpreter import Sandbox

load_dotenv()
console = Console()
# Configure loguru for colorful output (default is colorful in terminal)
logger.add(
    lambda msg: print(msg, end=""),
    colorize=True,
    format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <green>{message}</green>"
    if "INFO" in "{level}"
    else "<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{message}</cyan>",
)


def show_success(msg):
    console.print(Panel(f"[green]✅ {msg}", title="Success", style="green"))


def show_error(msg):
    console.print(Panel(f"[red]❌ {msg}", title="Error", style="red"))


def show_info(msg):
    console.print(f"[cyan]{msg}[/cyan]")


def print_agent_response(text: str, title: str = "BlitzCoder"):
    """Display agent output inside a Rich panel box with orange color"""
    console.print(
        Panel.fit(
            Markdown(text),
            title=f"[bold orange1]{title}[/bold orange1]",
            border_style="orange1",
        )
    )


def show_code(code: str, lang: str = "python"):
    syntax = Syntax(code, lang, theme="monokai", line_numbers=True)
    console.print(syntax)


@tool
def run_shell_command_in_sandbox(
    command: str, cwd: str = "/", timeout: int = 60
) -> str:
    """
    Executes a shell command (like ls, git, ruff, find, curl) in a secure, isolated sandbox.
    This is the ONLY safe way to run general-purpose shell commands.
    The sandbox is ephemeral, has a full filesystem, and common command-line tools installed.

    Args:
        command (str): The shell command to execute.
        cwd (str): The working directory in the sandbox where the command should be run. Defaults to '/'.
        timeout (int): The maximum time in seconds to wait for the command to complete.

    Returns:
        str: A JSON string containing the command's 'stdout', 'stderr', and 'exit_code'.
    """
    show_info(f"Executing shell command in E2B sandbox: '{command}'")
    try:
        # Use the 'with' statement for a clean, secure sandbox for each execution.
        with Sandbox() as sandbox:
            exec_result = sandbox.commands.run(command, cwd=cwd, timeout=timeout)

            output = {
                "stdout": exec_result.stdout,
                "stderr": exec_result.stderr,
                "exit_code": exec_result.exit_code,
            }

            if exec_result.exit_code != 0:
                show_error(
                    f"Sandbox shell command failed with exit code {exec_result.exit_code}."
                )
                # Optionally show stderr to the user for immediate feedback
                if exec_result.stderr:
                    console.print(
                        Panel(
                            exec_result.stderr,
                            title="[bold red]Stderr[/bold red]",
                            border_style="red",
                        )
                    )
            else:
                show_success("Sandbox shell command executed successfully.")

            return json.dumps(output, indent=2)

    except Exception as e:
        error_msg = f"An infrastructure error occurred while trying to run the shell command in the sandbox: {e}"
        show_error(error_msg)
        traceback.print_exc()
        return json.dumps({"error": error_msg, "exit_code": -1})


if __name__ == "__main__":
    # Example command to run inside the sandbox
    shell_cmd = "df -h"
    result_json = run_shell_command_in_sandbox.invoke(shell_cmd)

    print_agent_response(
        f"Command Output:\n\n```json\n{result_json}\n```", title="Sandbox Output"
    )
