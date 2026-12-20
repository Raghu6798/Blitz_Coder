"""Tests for Rich terminal UI rendering, live streaming, TTFT (ms), and TPS metrics."""

from __future__ import annotations

import io
import sys
import threading
import time
from pathlib import Path
from typing import Iterator, List, Optional
from unittest.mock import patch

import pytest
from click.testing import CliRunner
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGenerationChunk
from langchain_core.tools import tool
from langgraph.store.memory import InMemoryStore
from rich.console import Console

BLITZ_CLI_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = BLITZ_CLI_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(BLITZ_CLI_ROOT) not in sys.path:
    sys.path.insert(0, str(BLITZ_CLI_ROOT))

from blitzcoder import agent, platform_utils, ui  # noqa: E402
from blitzcoder.cli import cli  # noqa: E402


def _capture_console(width: int = 100) -> tuple[Console, io.StringIO]:
    buf = io.StringIO()
    return Console(file=buf, width=width, force_terminal=False, color_system=None), buf


def test_welcome_banner_adapts_without_wrapping_ascii_art():
    """Welcome banner falls back cleanly on narrow terminals and expands cleanly on wide ones."""
    narrow_console, narrow_buf = _capture_console(width=72)
    with patch.object(ui, "console", narrow_console):
        ui.print_welcome_banner()
    narrow_out = narrow_buf.getvalue()
    assert "B L I T Z C O D E R" in narrow_out
    assert "██████╗" not in narrow_out

    wide_console, wide_buf = _capture_console(width=120)
    with patch.object(ui, "console", wide_console):
        ui.print_welcome_banner()
    wide_out = wide_buf.getvalue()
    assert "██████╗" in wide_out


def test_status_helpers_deduplicate_icons_and_handle_brackets():
    """Success, error, and info helpers must not duplicate icons or crash on brackets."""
    test_console, buf = _capture_console(width=100)
    with patch.object(ui, "console", test_console):
        ui.show_success("✅ Model ready")
        ui.show_error("❌ Failed with [unclosed] and [/badtag]")
        ui.show_info("Status [INFO] raw [0]")

    output = buf.getvalue()
    assert "✅ ✅" not in output
    assert "❌ ❌" not in output
    assert "✅ Model ready" in output
    assert "❌ Failed with [unclosed] and [/badtag]" in output
    assert "Status [INFO] raw [0]" in output


def test_print_agent_response_displays_ttft_ms_and_tps():
    """Agent response panel displays TTFT in ms and TPS using Rich."""
    test_console, buf = _capture_console(width=100)
    metrics = ui.ResponseMetrics(
        ttft_ms=245.3,
        tps=84.2,
        output_tokens=42,
        generation_time_s=0.50,
        total_time_s=0.75,
        is_estimated=False,
    )
    with patch.object(ui, "console", test_console):
        ui.print_agent_response("Hello world!", metrics=metrics)

    output = buf.getvalue()
    assert "BlitzCoder" in output
    assert "Hello world!" in output
    assert "TTFT: 245.3 ms" in output
    assert "TPS: 84.2 tok/s" in output
    assert "42 tok" in output


def test_format_response_metrics_compact_on_narrow_width():
    """Narrow terminals keep TTFT (ms) and TPS visible without truncation."""
    metrics = ui.ResponseMetrics(
        ttft_ms=120.5,
        tps=55.0,
        output_tokens=20,
        generation_time_s=0.36,
        total_time_s=0.48,
        is_estimated=True,
    )
    compact = ui.format_response_metrics(metrics, width=50)
    assert "120.5 ms" in compact
    assert "55.0 tok/s" in compact
    assert "0.48 s" not in compact


def test_run_agent_with_memory_reports_ttft_and_tps_excluding_tool_time():
    """TTFT (ms) and TPS measure LLM response generation and exclude tool execution delays."""

    class FakeClock:
        def __init__(self, start: float = 100.0) -> None:
            self._lock = threading.Lock()
            self._t = start

        def now(self) -> float:
            with self._lock:
                return self._t

        def advance(self, seconds: float) -> None:
            with self._lock:
                self._t += seconds

    clock = FakeClock()

    @tool
    def slow_lookup(name: str) -> str:
        """Simulate a local tool call that takes noticeable wall time."""
        clock.advance(2.500)
        return f"found:{name}"

    class StreamingToolThenAnswerModel(BaseChatModel):
        step: int = 0

        @property
        def _llm_type(self) -> str:
            return "dummy-stream"

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            raise NotImplementedError

        def _stream(
            self,
            messages: List[BaseMessage],
            stop=None,
            run_manager: Optional[CallbackManagerForLLMRun] = None,
            **kwargs,
        ) -> Iterator[ChatGenerationChunk]:
            self.step += 1
            if self.step == 1:
                clock.advance(0.200)
                chunk = ChatGenerationChunk(
                    message=AIMessageChunk(
                        content="",
                        tool_calls=[
                            {
                                "name": "slow_lookup",
                                "args": {"name": "a.py"},
                                "id": "t1",
                            }
                        ],
                        tool_call_chunks=[
                            {
                                "name": "slow_lookup",
                                "args": '{"name": "a.py"}',
                                "id": "t1",
                                "index": 0,
                            }
                        ],
                        usage_metadata={
                            "input_tokens": 12,
                            "output_tokens": 5,
                            "total_tokens": 17,
                        },
                    )
                )
                if run_manager:
                    run_manager.on_llm_new_token("", chunk=chunk)
                yield chunk
                return

            clock.advance(0.125)
            chunks = [
                ("Hello ", 2, 0.0),
                ("from ", 4, 0.050),
                ("BlitzCoder!", 6, 0.050),
            ]
            for tok, out_t, step_s in chunks:
                if step_s:
                    clock.advance(step_s)
                chunk = ChatGenerationChunk(
                    message=AIMessageChunk(
                        content=[{"type": "text", "text": tok}],
                        usage_metadata={
                            "input_tokens": 0,
                            "output_tokens": out_t,
                            "total_tokens": out_t,
                        },
                    )
                )
                if run_manager:
                    run_manager.on_llm_new_token(tok, chunk=chunk)
                yield chunk

        def bind_tools(self, tools, **kwargs):
            return self

    test_console, buf = _capture_console(width=100)
    graph = agent.build_semantic_graph(tools=[slow_lookup], store=InMemoryStore())
    with (
        patch.object(ui, "console", test_console),
        patch.object(agent, "_now", side_effect=clock.now),
        patch.object(
            agent, "get_gemini_model", return_value=StreamingToolThenAnswerModel()
        ),
    ):
        metrics = agent.run_agent_with_memory("Inspect a.py", graph=graph)

    assert metrics is not None
    assert not metrics.is_estimated
    assert metrics.output_tokens == 12
    assert metrics.ttft_ms == pytest.approx(125.0, rel=1e-6)
    assert metrics.tps == pytest.approx(100.0, rel=1e-6)
    assert metrics.total_time_s == pytest.approx(2.925, rel=1e-6)

    output = buf.getvalue()
    assert "Hello from BlitzCoder!" in output
    assert "TTFT: 125.0 ms" in output
    assert "TPS: 100.0 tok/s" in output


def test_run_agent_with_memory_fallback_for_non_callback_mock():
    """Fallback metrics work cleanly when a mock model does not fire LangChain callbacks."""

    class PlainFakeModel:
        def bind_tools(self, tools):
            return self

        def stream(self, messages):
            time.sleep(0.02)
            yield AIMessageChunk(content="Quick fallback response")

    test_console, buf = _capture_console(width=100)
    graph = agent.build_semantic_graph(tools=[], store=InMemoryStore())
    with (
        patch.object(ui, "console", test_console),
        patch.object(agent, "get_gemini_model", return_value=PlainFakeModel()),
    ):
        metrics = agent.run_agent_with_memory("Hi", graph=graph)

    assert metrics is not None
    assert metrics.is_estimated
    assert metrics.output_tokens >= 1
    assert metrics.ttft_ms > 0.0
    assert metrics.tps > 0.0

    output = buf.getvalue()
    assert "Quick fallback response" in output
    assert "TTFT:" in output
    assert "ms" in output
    assert "TPS:" in output
    assert "tok/s" in output


def test_search_memories_renders_rich_output():
    """search_memories renders cleanly with Rich when memories are absent or present."""
    test_console, buf = _capture_console(width=100)
    store = InMemoryStore()
    with (
        patch.object(ui, "console", test_console),
        patch.object(agent, "semantic_memory_store", store),
    ):
        agent.search_memories("u1", "fastapi")
        assert "No memories found" in buf.getvalue()

        buf.truncate(0)
        buf.seek(0)
        store.put(
            ("u1", "memories"),
            "m1",
            {"memory": "FastAPI REST API", "context": "conversation"},
        )
        agent.search_memories("u1", "FastAPI")

    table_out = buf.getvalue()
    assert "Memories for 'FastAPI' (1)" in table_out
    assert "FastAPI REST API" in table_out


def test_print_shell_command_renders_prompts_and_handles_brackets():
    """Shell command panels adapt prompt prefixes and survive Rich markup brackets."""
    test_console, buf = _capture_console(width=100)
    with patch.object(ui, "console", test_console):
        ui.print_shell_command(
            "Get-ChildItem [a-z]*\nWrite-Output '[ok]'",
            shell_label="PowerShell",
            cwd="C:\\repo",
        )
        ui.print_shell_command("ls -la", shell_label="Shell (bash)")
        ui.print_shell_command("dir", shell_label="CMD")

    output = buf.getvalue()
    assert "⚡ PowerShell" in output
    assert "PS> Get-ChildItem [a-z]*" in output
    assert "Write-Output '[ok]'" in output
    assert "cwd: C:\\repo" in output
    assert "⚡ Shell (bash)" in output
    assert "$ ls -la" in output
    assert "⚡ CMD" in output
    assert "> dir" in output


def test_run_agent_with_memory_displays_shell_and_powershell_commands():
    """Agent execution displays PowerShell/shell commands invoked via tool calls."""
    executed: list[str] = []

    @tool
    def run_persistent_shell(command: str, timeout: int = 30) -> str:
        """Execute command in persistent shell."""
        executed.append(command)
        return "ok-ps"

    @tool
    def run_shell_commands(
        command: str, cwd: Optional[str] = None, timeout: int = 60
    ) -> str:
        """Execute one-off shell command."""
        executed.append(command)
        return "ok-sh"

    class ShellCallingModel(BaseChatModel):
        step: int = 0

        @property
        def _llm_type(self) -> str:
            return "dummy-shell"

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            raise NotImplementedError

        def _stream(
            self,
            messages: List[BaseMessage],
            stop=None,
            run_manager: Optional[CallbackManagerForLLMRun] = None,
            **kwargs,
        ) -> Iterator[ChatGenerationChunk]:
            import json

            self.step += 1
            if self.step == 1:
                ps_args = {"command": "Get-ChildItem -Force"}
                sh_args = {"command": "git status --short", "cwd": "/tmp/app"}
                chunk = ChatGenerationChunk(
                    message=AIMessageChunk(
                        content="",
                        tool_calls=[
                            {
                                "name": "run_persistent_shell",
                                "args": ps_args,
                                "id": "c1",
                            },
                            {"name": "run_shell_commands", "args": sh_args, "id": "c2"},
                        ],
                        tool_call_chunks=[
                            {
                                "name": "run_persistent_shell",
                                "args": json.dumps(ps_args),
                                "id": "c1",
                                "index": 0,
                            },
                            {
                                "name": "run_shell_commands",
                                "args": json.dumps(sh_args),
                                "id": "c2",
                                "index": 1,
                            },
                        ],
                    )
                )
                if run_manager:
                    run_manager.on_llm_new_token("", chunk=chunk)
                yield chunk
                return

            chunk = ChatGenerationChunk(
                message=AIMessageChunk(
                    content="Checked directory and git status.",
                    usage_metadata={
                        "input_tokens": 5,
                        "output_tokens": 8,
                        "total_tokens": 13,
                    },
                )
            )
            if run_manager:
                run_manager.on_llm_new_token(
                    "Checked directory and git status.", chunk=chunk
                )
            yield chunk

        def bind_tools(self, tools, **kwargs):
            return self

    ps_spec = platform_utils.ShellSpec(
        executable="powershell.exe",
        args=("powershell.exe", "-NoLogo", "-NoExit", "-Command", "-"),
        family="powershell",
    )
    test_console, buf = _capture_console(width=100)
    graph = agent.build_semantic_graph(
        tools=[run_persistent_shell, run_shell_commands], store=InMemoryStore()
    )
    with (
        patch.object(ui, "console", test_console),
        patch.object(agent, "resolve_shell_spec", return_value=ps_spec),
        patch.object(agent, "is_windows", return_value=True),
        patch.object(agent, "get_gemini_model", return_value=ShellCallingModel()),
    ):
        agent.run_agent_with_memory("Inspect workspace", graph=graph)

    assert executed == ["Get-ChildItem -Force", "git status --short"]
    output = buf.getvalue()
    assert "⚡ PowerShell" in output
    assert "PS> Get-ChildItem -Force" in output
    assert "⚡ Shell (cmd)" in output
    assert "> git status --short" in output
    assert "cwd: /tmp/app" in output
    assert "Checked directory and git status." in output


def test_chat_skips_blank_input_and_exits_cleanly():
    """Interactive chat loop ignores blank lines and exits cleanly without traceback."""
    test_console, buf = _capture_console(width=100)
    runner = CliRunner()
    with (
        patch("blitzcoder.cli.cli_coder.console", test_console),
        patch("blitzcoder.ui.console", test_console),
        patch("blitzcoder.llm.setup_api_keys"),
        patch("blitzcoder.cli.cli_coder.Prompt.ask", side_effect=["   ", "bye"]),
    ):
        result = runner.invoke(cli, ["chat"])

    assert result.exit_code == 0
    assert "Exiting interactive agent loop." in buf.getvalue()
