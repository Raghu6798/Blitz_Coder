"""Tests for Rich terminal UI rendering, live streaming, TTFT (ms), and TPS metrics."""

from __future__ import annotations

import io
import sys
import time
from pathlib import Path
from typing import Iterator, List, Optional
from unittest.mock import patch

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

from blitzcoder import agent, ui  # noqa: E402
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

    @tool
    def slow_lookup(name: str) -> str:
        """Simulate a local tool call that takes noticeable wall time."""
        time.sleep(0.18)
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
                time.sleep(0.03)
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

            time.sleep(0.05)
            for tok, out_t in [("Hello ", 2), ("from ", 4), ("BlitzCoder!", 6)]:
                time.sleep(0.04)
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
        patch.object(
            agent, "get_gemini_model", return_value=StreamingToolThenAnswerModel()
        ),
    ):
        metrics = agent.run_agent_with_memory("Inspect a.py", graph=graph)

    assert metrics is not None
    assert not metrics.is_estimated
    assert metrics.output_tokens == 12
    # TTFT for the response step (~90 ms) must not include the 180 ms tool delay.
    assert 40.0 <= metrics.ttft_ms < 170.0
    assert metrics.tps > 0.0

    output = buf.getvalue()
    assert "Hello from BlitzCoder!" in output
    assert f"TTFT: {metrics.ttft_ms:.1f} ms" in output
    assert f"TPS: {metrics.tps:.1f} tok/s" in output


def test_run_agent_with_memory_fallback_for_non_callback_mock():
    """Fallback metrics work cleanly when a mock model does not fire LangChain callbacks."""

    class PlainFakeModel:
        def bind_tools(self, tools):
            return self

        def stream(self, messages):
            time.sleep(0.03)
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
    assert metrics.ttft_ms >= 10.0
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
