"""Terminal UI helpers for BlitzCoder built on Rich with lazy heavy formatters."""

from __future__ import annotations

import os

from rich.console import Console, Group
from rich.panel import Panel
from rich.text import Text

from blitzcoder.common import safe_load_dotenv
from blitzcoder.platform_utils import (
    configure_utf8_console,
    get_panel_width,
    normalize_path,
)

safe_load_dotenv()
configure_utf8_console()

console = Console()


def show_success(msg: str) -> None:
    """Display a success panel."""
    console.print(Panel(f"[green]✅ {msg}", title="Success", style="green"))


def show_error(msg: str) -> None:
    """Display an error panel."""
    console.print(Panel(f"[red]❌ {msg}", title="Error", style="red"))


def show_info(msg: str) -> None:
    """Display an informational status line."""
    console.print(f"[cyan]{msg}[/cyan]")


def print_agent_response(text: str, title: str = "BlitzCoder") -> None:
    """Display Markdown agent output inside a styled Rich panel."""
    from rich.markdown import Markdown

    console.print(
        Panel.fit(
            Markdown(text),
            title=f"[bold orange1]{title}[/bold orange1]",
            border_style="orange1",
        )
    )


def show_code(code: str, lang: str = "python") -> None:
    """Syntax-highlight code in the terminal."""
    from rich.syntax import Syntax

    console.print(Syntax(code, lang, theme="monokai", line_numbers=True))


def log_stream_line(line: str) -> None:
    """Route a streaming subprocess output line to error or info formatting."""
    stripped = line.rstrip()
    if "ERROR" in line or "Traceback" in line or "CRITICAL" in line:
        show_error(stripped)
    else:
        show_info(stripped)


def build_rich_tree(root_path: str):
    """Build a Rich Tree view for a directory."""
    from rich.tree import Tree

    resolved = normalize_path(root_path)
    root_name = os.path.basename(os.path.abspath(resolved)) or resolved
    tree = Tree(f"📁 [bold blue]{root_name}[/bold blue]")

    def add_nodes(directory: str, branch: Tree) -> None:
        try:
            for entry in sorted(os.listdir(directory)):
                full_path = os.path.join(directory, entry)
                if os.path.isdir(full_path):
                    sub_branch = branch.add(f"📁 [bold]{entry}[/bold]")
                    add_nodes(full_path, sub_branch)
                else:
                    branch.add(f"📄 {entry}")
        except PermissionError:
            branch.add("[red]Permission Denied[/red]")

    add_nodes(resolved, tree)
    return tree


def print_welcome_banner() -> None:
    """Print the welcome banner sized cleanly for the active terminal."""
    from rich.markdown import Markdown

    banner_text = Text(
        """
      ██████╗ ██╗     ██╗████████╗███████╗ ██████╗ ██████╗ ██████╗ ███████╗██████╗
      ██╔══██╗██║     ██║╚══██╔══╝╚══███╔╝██╔════╝██╔═══██╗██╔══██╗██╔════╝██╔══██╗
      ██████╔╝██║     ██║   ██║     ███╔╝ ██║     ██║   ██║██║  ██║█████╗  ██████╔╝
      ██╔══██╗██║     ██║   ██║    ███╔╝  ██║     ██║   ██║██║  ██║██╔══╝  ██╔══██╗
      ██████╔╝███████╗██║   ██║   ███████╗╚██████╗╚██████╔╝██████╔╝███████╗██║  ██║
      ╚═════╝ ╚══════╝╚═╝   ╚═╝   ╚══════╝ ╚═════╝ ╚═════╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝
      """,
        style="orange1",
        justify="center",
    )

    welcome_message = Markdown(
        """
### Welcome to BlitzCoder! Your AI-Powered Development Assistant.
This tool leverages AI to help you with a wide range of development tasks, right from your terminal.

---
### Key Capabilities:
* **Project Scaffolding:** Generate entire, production-ready project structures for any framework.
* **Code Generation & Refactoring:** Write, explain, and refactor code in any language.
* **Cross-Platform Execution:** Run local shell commands natively (Windows, macOS, Linux).
* **Debugging Assistance:** Run servers (FastAPI, Node.js), capture logs, and get AI-powered suggestions for errors.
* **Filesystem Operations:** Navigate your codebase, inspect files, and manage your project directory.
* **Semantic Memory:** Remembers the context of your conversation for more relevant assistance over time.

---
### How to Use:
Simply type your request in plain English. Here are some examples:
- `scaffold a new go project for a REST API with Fiber`
- `run the ruff formatter on my current directory`
- `explain the code in src/main.py`
- `search: what was the database model we discussed earlier?`
"""
    )

    panel = Panel(
        Group(banner_text, welcome_message),
        title="[bold orange1]⚡ BLITZCODER CLI[/bold orange1]",
        subtitle="[orange1]AI-Powered Dev Assistant[/orange1]",
        border_style="orange1",
        width=get_panel_width(console, max_width=140),
        expand=True,
        padding=(2, 2),
    )
    console.print(panel)
