"""Terminal UI helpers for BlitzCoder built on Rich with lazy heavy formatters."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from rich.console import Console, Group
from rich.errors import MarkupError
from rich.panel import Panel
from rich.table import Table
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

_BANNER_ART_LINES = (
    "██████╗ ██╗     ██╗████████╗███████╗ ██████╗ ██████╗ ██████╗ ███████╗██████╗",
    "██╔══██╗██║     ██║╚══██╔══╝╚══███╔╝██╔════╝██╔═══██╗██╔══██╗██╔════╝██╔══██╗",
    "██████╔╝██║     ██║   ██║     ███╔╝ ██║     ██║   ██║██║  ██║█████╗  ██████╔╝",
    "██╔══██╗██║     ██║   ██║    ███╔╝  ██║     ██║   ██║██║  ██║██╔══╝  ██╔══██╗",
    "██████╔╝███████╗██║   ██║   ███████╗╚██████╗╚██████╔╝██████╔╝███████╗██║  ██║",
    "╚═════╝ ╚══════╝╚═╝   ╚═╝   ╚══════╝ ╚═════╝ ╚═════╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝",
)
_BANNER_ART_WIDTH = max(len(line) for line in _BANNER_ART_LINES)


@dataclass(frozen=True)
class ResponseMetrics:
    """Timing and token-throughput metrics for a generated assistant response."""

    ttft_ms: float
    tps: float
    output_tokens: int
    generation_time_s: float
    total_time_s: float
    is_estimated: bool = False


def _safe_markup_text(message: str, *, style: str = "") -> Text:
    """Parse Rich markup safely, falling back to literal text on unbalanced tags."""
    try:
        return Text.from_markup(message, style=style)
    except MarkupError:
        return Text(message, style=style)


def _strip_leading_prefix(message: str, prefix: str) -> str:
    """Avoid duplicating status icons when callers already include them."""
    stripped = message.lstrip()
    if stripped.startswith(prefix):
        return stripped[len(prefix) :].lstrip()
    return message


def format_response_metrics(
    metrics: ResponseMetrics, *, width: Optional[int] = None
) -> str:
    """Format TTFT (ms) and TPS into a Rich markup status line sized to fit the panel."""
    panel_width = (
        width if width is not None else get_panel_width(console, max_width=140)
    )
    ttft_str = f"{metrics.ttft_ms:.1f} ms"
    tps_str = f"{metrics.tps:.1f} tok/s"
    if panel_width < 72:
        return f"[cyan]TTFT:[/cyan] [bold]{ttft_str}[/bold] [dim]•[/dim] [cyan]TPS:[/cyan] [bold]{tps_str}[/bold]"

    tok_prefix = "~" if metrics.is_estimated else ""
    return (
        f"[dim]⚡[/dim] [cyan]TTFT:[/cyan] [bold]{ttft_str}[/bold] "
        f"[dim]•[/dim] [cyan]TPS:[/cyan] [bold]{tps_str}[/bold] "
        f"[dim]• {tok_prefix}{metrics.output_tokens} tok • {metrics.total_time_s:.2f} s[/dim]"
    )


def show_success(msg: str) -> None:
    """Display a success panel."""
    clean_msg = _strip_leading_prefix(msg, "✅")
    body = Text.assemble(
        ("✅ ", "bold green"), _safe_markup_text(clean_msg, style="green")
    )
    console.print(
        Panel.fit(body, title="[bold green]Success[/bold green]", border_style="green")
    )


def show_error(msg: str) -> None:
    """Display an error panel."""
    clean_msg = _strip_leading_prefix(msg, "❌")
    body = Text.assemble(("❌ ", "bold red"), _safe_markup_text(clean_msg, style="red"))
    console.print(
        Panel.fit(body, title="[bold red]Error[/bold red]", border_style="red")
    )


def show_info(msg: str) -> None:
    """Display an informational status line."""
    console.print(_safe_markup_text(msg, style="cyan"))


def build_agent_response_panel(
    text: str,
    title: str = "BlitzCoder",
    *,
    subtitle: Optional[str] = None,
    metrics: Optional[ResponseMetrics] = None,
    panel_width: Optional[int] = None,
) -> Panel:
    """Build a styled Rich Panel containing Markdown agent output and optional metrics."""
    from rich.markdown import Markdown

    resolved_width = (
        panel_width
        if panel_width is not None
        else get_panel_width(console, max_width=140)
    )
    panel_subtitle = subtitle
    if panel_subtitle is None and metrics is not None:
        panel_subtitle = format_response_metrics(metrics, width=resolved_width)

    padding = (1, 2) if resolved_width >= 60 else (0, 1)
    return Panel(
        Markdown(text),
        title=f"[bold orange1]{title}[/bold orange1]",
        subtitle=panel_subtitle,
        subtitle_align="right",
        border_style="orange1",
        width=resolved_width,
        expand=True,
        padding=padding,
    )


def print_agent_response(
    text: str,
    title: str = "BlitzCoder",
    metrics: Optional[ResponseMetrics] = None,
) -> None:
    """Display Markdown agent output inside a styled Rich panel."""
    console.print(build_agent_response_panel(text, title=title, metrics=metrics))


def _shell_prompt_prefix(shell_label: str) -> str:
    """Return a clean prompt prefix matching the active shell label."""
    normalized = shell_label.lower()
    if "powershell" in normalized:
        return "PS> "
    if "cmd" in normalized:
        return "> "
    return "$ "


def build_shell_command_panel(
    command: str,
    *,
    shell_label: str = "PowerShell",
    cwd: Optional[str] = None,
    panel_width: Optional[int] = None,
) -> Panel:
    """Build a styled Rich panel displaying a shell/PowerShell command run by the agent."""
    prefix = _shell_prompt_prefix(shell_label)
    lines = command.strip().splitlines() or [command.strip()]
    body = Text(overflow="fold")
    for idx, line in enumerate(lines):
        if idx > 0:
            body.append("\n")
        body.append(prefix if idx == 0 else " " * len(prefix), style="bold orange1")
        body.append(line, style="bold white")

    title = Text(f"⚡ {shell_label}", style="bold cyan")
    subtitle = Text(f"cwd: {cwd}", style="dim") if cwd else None
    if panel_width is not None:
        return Panel(
            body,
            title=title,
            subtitle=subtitle,
            subtitle_align="right",
            border_style="cyan",
            width=panel_width,
            expand=False,
            padding=(0, 1),
        )
    return Panel.fit(
        body,
        title=title,
        subtitle=subtitle,
        subtitle_align="right",
        border_style="cyan",
        padding=(0, 1),
    )


def print_shell_command(
    command: str,
    *,
    shell_label: str = "PowerShell",
    cwd: Optional[str] = None,
    target_console: Optional[Console] = None,
) -> None:
    """Display a shell/PowerShell command executed by the agent."""
    if not command.strip():
        return
    active_console = target_console if target_console is not None else console
    active_console.print(
        build_shell_command_panel(
            command,
            shell_label=shell_label,
            cwd=cwd,
        )
    )


def print_response_metrics(metrics: ResponseMetrics) -> None:
    """Display response TTFT and TPS metrics as a compact Rich summary bar."""
    tok_prefix = "~" if metrics.is_estimated else ""
    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_row(
        "[dim]⚡ Metrics[/dim]",
        f"[cyan]TTFT:[/cyan] [bold]{metrics.ttft_ms:.1f} ms[/bold]",
        f"[cyan]TPS:[/cyan] [bold]{metrics.tps:.1f} tok/s[/bold]",
        f"[dim]{tok_prefix}{metrics.output_tokens} tok[/dim]",
        f"[dim]{metrics.total_time_s:.2f} s[/dim]",
    )
    console.print(table)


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

    panel_width = get_panel_width(console, max_width=140)
    pad_x = 1 if panel_width < 84 else 2
    inner_width = panel_width - 2 - (2 * pad_x)

    if inner_width >= _BANNER_ART_WIDTH:
        banner_text = Text(
            "\n".join(_BANNER_ART_LINES), style="orange1", justify="center"
        )
    else:
        banner_text = Text(
            "⚡ B L I T Z C O D E R ⚡",
            style="bold orange1",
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
        Group(banner_text, Text(""), welcome_message),
        title="[bold orange1]⚡ BLITZCODER CLI[/bold orange1]",
        subtitle="[orange1]AI-Powered Dev Assistant[/orange1]",
        border_style="orange1",
        width=panel_width,
        expand=True,
        padding=(1, pad_x),
    )
    console.print(panel)
