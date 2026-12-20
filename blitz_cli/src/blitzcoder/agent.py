"""LangGraph agent graph, semantic memory store, and execution helpers."""

from __future__ import annotations

import ast
import json
import os
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, List, Optional

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    SystemMessage,
)
from langchain_core.outputs import (
    ChatGeneration,
    ChatGenerationChunk,
    GenerationChunk,
    LLMResult,
)
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore
from rich.live import Live
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from blitzcoder import ui as _ui
from blitzcoder.common import LazyHuggingFaceEmbeddings, extract_text_content
from blitzcoder.llm import DEFAULT_MODEL, get_gemini_model
from blitzcoder.platform_utils import get_panel_width, is_windows, resolve_shell_spec
from blitzcoder.prompts import build_system_prompt
from blitzcoder.tools import get_all_tools
from blitzcoder.ui import (
    ResponseMetrics,
    build_agent_response_panel,
    console,
    print_agent_response,
    print_response_metrics,
    print_shell_command,
    show_info,
)

_DEFAULT_CONSOLE = console


def _active_console():
    """Return the active Rich Console, honoring patches to either ui.console or agent.console."""
    return _ui.console if console is _DEFAULT_CONSOLE else console


def _now() -> float:
    """Return monotonic clock seconds for response timing."""
    return time.perf_counter()


class AgentState(MessagesState):
    """LangGraph state carrying conversation messages and document references."""

    documents: list[str]


hf = LazyHuggingFaceEmbeddings()

semantic_memory_store = InMemoryStore(
    index={
        "embed": hf,
        "dims": 768,
        "fields": ["memory", "$"],
    }
)


@dataclass
class _RunTiming:
    """Timing and token counters for a single LLM invocation."""

    started_at: float
    first_output_at: Optional[float] = None
    first_text_at: Optional[float] = None
    last_output_at: Optional[float] = None
    ended_at: Optional[float] = None
    first_chunk_tokens: int = 0
    streamed_tokens: int = 0
    final_output_tokens: Optional[int] = None
    saw_text: bool = False


def _extract_output_tokens(message: Any) -> int:
    """Extract output token count from LangChain usage/response metadata when present."""
    usage = getattr(message, "usage_metadata", None)
    if isinstance(usage, dict):
        out_tokens = usage.get("output_tokens")
        if isinstance(out_tokens, (int, float)) and out_tokens > 0:
            return int(out_tokens)

    resp_meta = getattr(message, "response_metadata", None)
    if isinstance(resp_meta, dict):
        token_usage = resp_meta.get("token_usage") or resp_meta.get("usage")
        if isinstance(token_usage, dict):
            for key in ("completion_tokens", "output_tokens", "candidates_token_count"):
                val = token_usage.get(key)
                if isinstance(val, (int, float)) and val > 0:
                    return int(val)
    return 0


def _has_nonempty_thinking(content: Any) -> bool:
    """Return True if multimodal block content contains a non-empty thinking block."""
    if isinstance(content, list):
        return any(
            isinstance(item, dict)
            and item.get("type") == "thinking"
            and bool(item.get("thinking"))
            for item in content
        )
    return False


def _run_token_count(run: _RunTiming) -> int:
    """Return authoritative token count from LLM end metadata or streamed deltas."""
    return (
        run.final_output_tokens
        if run.final_output_tokens is not None
        else run.streamed_tokens
    )


def _resolve_token_count(
    primary_tokens: int, fallback_tokens: int, output_text: str
) -> tuple[int, bool]:
    """Resolve final output token count, falling back to a ~4 chars/token estimate."""
    if primary_tokens > 0:
        return primary_tokens, False
    if fallback_tokens > 0:
        return fallback_tokens, False
    stripped = output_text.strip()
    if stripped:
        return max(1, (len(stripped) + 3) // 4), True
    return 0, False


def _compute_runs_tps(
    text_runs: list[_RunTiming],
    *,
    raw_tokens: int,
    is_estimated: bool,
    now: float,
) -> tuple[float, float]:
    """Compute (tps, active_generation_duration_s) across text-producing LLM runs."""
    if is_estimated:
        decode_s = sum(
            run.last_output_at - run.first_output_at
            for run in text_runs
            if run.first_output_at is not None
            and run.last_output_at is not None
            and run.last_output_at > run.first_output_at
        )
        duration = (
            decode_s
            if decode_s >= 0.05
            else sum(
                max((run.ended_at or run.last_output_at or now) - run.started_at, 1e-6)
                for run in text_runs
            )
        )
        tps = raw_tokens / max(duration, 1e-6) if raw_tokens > 0 else 0.0
        return tps, duration

    tps_tokens = 0
    duration = 0.0
    for run in text_runs:
        run_tokens = _run_token_count(run)
        decode_s = (
            run.last_output_at - run.first_output_at
            if run.first_output_at is not None and run.last_output_at is not None
            else 0.0
        )
        if decode_s >= 0.05 and run_tokens > run.first_chunk_tokens:
            tps_tokens += run_tokens - run.first_chunk_tokens
            duration += decode_s
        else:
            call_end = run.ended_at or run.last_output_at or now
            tps_tokens += run_tokens
            duration += max(call_end - run.started_at, 1e-6)

    tps = tps_tokens / max(duration, 1e-6) if raw_tokens > 0 else 0.0
    return tps, duration


_SHELL_TOOL_NAMES = frozenset(
    {"run_persistent_shell", "windows_powershell_command", "run_shell_commands"}
)


def _resolve_shell_label(tool_name: str) -> str:
    """Return a concise human-readable shell name for a shell tool call."""
    if tool_name == "run_shell_commands":
        return "Shell (cmd)" if is_windows() else "Shell (sh)"
    spec = resolve_shell_spec()
    if spec.family == "powershell":
        return "PowerShell"
    if spec.family == "cmd":
        return "CMD"
    return f"Shell ({os.path.basename(spec.executable)})"


def _parse_tool_inputs(
    input_str: str, inputs: Optional[dict[str, Any]]
) -> dict[str, Any]:
    """Extract normalized key/value arguments from LangChain tool callback inputs."""
    if isinstance(inputs, dict):
        return inputs
    text = (input_str or "").strip()
    if not text:
        return {}
    if text.startswith("{") and text.endswith("}"):
        for parser in (json.loads, ast.literal_eval):
            try:
                parsed = parser(text)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
    return {"command": text}


def _extract_shell_command_details(
    tool_name: str, input_str: str, inputs: Optional[dict[str, Any]]
) -> Optional[tuple[str, str, Optional[str]]]:
    """Return (command, shell_label, cwd) for shell tool invocations, else None."""
    if tool_name not in _SHELL_TOOL_NAMES:
        return None
    parsed = _parse_tool_inputs(input_str, inputs)
    raw_cmd = parsed.get("command")
    if not isinstance(raw_cmd, str) or not raw_cmd.strip():
        return None
    raw_cwd = parsed.get("cwd")
    cwd = str(raw_cwd).strip() if isinstance(raw_cwd, str) and raw_cwd.strip() else None
    return raw_cmd.strip(), _resolve_shell_label(tool_name), cwd


def _compact_command_preview(command: str, max_len: int = 56) -> str:
    """Collapse a potentially multi-line command into a single-line status preview."""
    first_line = " ".join(command.strip().splitlines()[:1]).strip()
    if len(first_line) <= max_len:
        return first_line
    return f"{first_line[: max_len - 3].rstrip()}..."


class _ResponseTracker(BaseCallbackHandler):
    """Thread-safe callback tracker capturing live status, TTFT (ms), and TPS."""

    def __init__(
        self,
        turn_start: float,
        *,
        on_shell_command: Optional[Callable[[str, str, Optional[str]], None]] = None,
    ) -> None:
        super().__init__()
        self.turn_start = turn_start
        self._lock = threading.Lock()
        self._runs: dict[Any, _RunTiming] = {}
        self._completed_text_runs: list[_RunTiming] = []
        self._displayed_tool_runs: set[Any] = set()
        self._on_shell_command = on_shell_command
        self._status = "Preparing context and waiting for Gemini..."
        self._output_text = ""
        self._first_response_ttft_ms: Optional[float] = None
        self._response_finished_at: Optional[float] = None

    def set_shell_command_handler(
        self, handler: Optional[Callable[[str, str, Optional[str]], None]]
    ) -> None:
        """Attach or detach the callback used to display executed shell commands."""
        with self._lock:
            self._on_shell_command = handler

    def on_chain_start(
        self,
        serialized: dict[str, Any],
        inputs: dict[str, Any],
        *,
        metadata: Optional[dict[str, Any]] = None,
        **kwargs: Any,
    ) -> Any:
        if not isinstance(metadata, dict):
            return
        node = metadata.get("langgraph_node")
        with self._lock:
            if node == "enhanced_llm" and not self._output_text:
                self._status = "Preparing context and waiting for Gemini..."
            elif node == "update_memory":
                self._status = "Saving memory..."
                if self._response_finished_at is None and (
                    self._completed_text_runs or self._output_text
                ):
                    self._response_finished_at = _now()

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[Any]],
        *,
        run_id: Any,
        **kwargs: Any,
    ) -> Any:
        now = _now()
        with self._lock:
            self._runs[run_id] = _RunTiming(started_at=now)
            if not self._output_text:
                self._status = "Waiting for Gemini response..."

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: Any,
        inputs: Optional[dict[str, Any]] = None,
        **kwargs: Any,
    ) -> Any:
        tool_name = (serialized or {}).get("name") or "tool"
        shell_details = _extract_shell_command_details(tool_name, input_str, inputs)
        handler: Optional[Callable[[str, str, Optional[str]], None]] = None

        with self._lock:
            if shell_details is not None:
                command, shell_label, cwd = shell_details
                preview = _compact_command_preview(command)
                self._status = f"Running {shell_label}: {preview}"
                if run_id not in self._displayed_tool_runs:
                    self._displayed_tool_runs.add(run_id)
                    handler = self._on_shell_command
            else:
                self._status = f"Running tool: {tool_name}..."

        if handler is not None and shell_details is not None:
            handler(*shell_details)

    def on_tool_end(self, output: Any, *, run_id: Any, **kwargs: Any) -> Any:
        with self._lock:
            self._status = "Waiting for Gemini response..."

    def on_tool_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> Any:
        with self._lock:
            self._status = "Waiting for Gemini response..."

    def on_llm_new_token(
        self,
        token: str | list[str | dict[str, Any]],
        *,
        chunk: Optional[GenerationChunk | ChatGenerationChunk] = None,
        run_id: Any,
        **kwargs: Any,
    ) -> Any:
        now = _now()
        msg = chunk.message if isinstance(chunk, ChatGenerationChunk) else None
        visible_text = (
            extract_text_content(msg.content)
            if msg is not None
            else extract_text_content(token)
        )
        has_thinking = (
            _has_nonempty_thinking(getattr(msg, "content", None))
            if msg is not None
            else False
        )
        chunk_tokens = _extract_output_tokens(msg) if msg is not None else 0

        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                run = _RunTiming(started_at=self.turn_start)
                self._runs[run_id] = run

            if visible_text or has_thinking or chunk_tokens > 0:
                if run.first_output_at is None:
                    run.first_output_at = now
                    run.first_chunk_tokens = chunk_tokens
                run.last_output_at = now
                run.streamed_tokens += chunk_tokens

            if visible_text:
                run.saw_text = True
                if run.first_text_at is None:
                    run.first_text_at = now
                if self._first_response_ttft_ms is None:
                    self._first_response_ttft_ms = max(
                        0.0, (run.first_text_at - run.started_at) * 1000.0
                    )
                self._status = "Streaming..."

    def on_llm_end(self, response: LLMResult, *, run_id: Any, **kwargs: Any) -> Any:
        now = _now()
        gen_tokens = 0
        if response.generations and response.generations[0]:
            gen = response.generations[0][0]
            if isinstance(gen, ChatGeneration):
                gen_tokens = _extract_output_tokens(gen.message)

        with self._lock:
            run = self._runs.pop(run_id, None)
            if run is not None:
                run.ended_at = now
                if gen_tokens > 0:
                    run.final_output_tokens = gen_tokens
                if run.saw_text:
                    self._completed_text_runs.append(run)
                    self._response_finished_at = run.last_output_at or now

    def on_llm_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> Any:
        with self._lock:
            self._runs.pop(run_id, None)

    def set_stream_progress(
        self, output_text: str, fallback_first_text_at: Optional[float]
    ) -> None:
        """Update the live streamed text buffer and fallback TTFT for non-callback mocks."""
        with self._lock:
            self._output_text = output_text
            if (
                self._first_response_ttft_ms is None
                and fallback_first_text_at is not None
            ):
                self._first_response_ttft_ms = max(
                    0.0, (fallback_first_text_at - self.turn_start) * 1000.0
                )
            if output_text and self._status not in {"Saving memory..."}:
                self._status = "Streaming..."

    def snapshot(self) -> tuple[str, str, Optional[float]]:
        """Return a thread-safe snapshot of (status, output_text, ttft_ms)."""
        with self._lock:
            return self._status, self._output_text, self._first_response_ttft_ms

    def finalize(
        self,
        output_text: str,
        *,
        fallback_first_text_at: Optional[float],
        fallback_last_text_at: Optional[float],
        fallback_tokens: int,
    ) -> Optional[ResponseMetrics]:
        """Compute final TTFT (ms) and TPS metrics for the generated response."""
        now = _now()
        with self._lock:
            text_runs = list(self._completed_text_runs)
            text_runs.extend(
                open_run for open_run in self._runs.values() if open_run.saw_text
            )
            finished_at = self._response_finished_at

        if text_runs:
            first_run = text_runs[0]
            first_text_at = first_run.first_text_at or fallback_first_text_at or now
            ttft_ms = max(0.0, (first_text_at - first_run.started_at) * 1000.0)
            raw_tokens, is_estimated = _resolve_token_count(
                sum(_run_token_count(run) for run in text_runs),
                fallback_tokens,
                output_text,
            )
            tps, tps_duration = _compute_runs_tps(
                text_runs,
                raw_tokens=raw_tokens,
                is_estimated=is_estimated,
                now=now,
            )
            end_ref = (
                finished_at
                or text_runs[-1].last_output_at
                or text_runs[-1].ended_at
                or now
            )
            total_time_s = max(end_ref - self.turn_start, 1e-6)
            return ResponseMetrics(
                ttft_ms=ttft_ms,
                tps=tps,
                output_tokens=raw_tokens,
                generation_time_s=tps_duration,
                total_time_s=total_time_s,
                is_estimated=is_estimated,
            )

        raw_tokens, is_estimated = _resolve_token_count(0, fallback_tokens, output_text)
        if raw_tokens <= 0:
            return None

        first_at = fallback_first_text_at or now
        last_at = fallback_last_text_at or first_at
        ttft_ms = max(0.0, (first_at - self.turn_start) * 1000.0)
        decode_s = last_at - first_at
        total_time_s = max(last_at - self.turn_start, 1e-6)
        tps_duration = decode_s if decode_s >= 0.05 else total_time_s
        tps = raw_tokens / max(tps_duration, 1e-6)
        return ResponseMetrics(
            ttft_ms=ttft_ms,
            tps=tps,
            output_tokens=raw_tokens,
            generation_time_s=tps_duration,
            total_time_s=total_time_s,
            is_estimated=is_estimated,
        )


class _AgentLiveDisplay:
    """Rich Live renderable showing status spinner or streaming Markdown panel."""

    def __init__(self, tracker: _ResponseTracker, active_console) -> None:
        self._tracker = tracker
        self._console = active_console
        self._spinner = Spinner("dots", style="orange1")

    def __rich__(self):
        status, output_text, ttft_ms = self._tracker.snapshot()
        elapsed_s = max(0.0, _now() - self._tracker.turn_start)
        if not output_text.strip():
            label = Text()
            label.append(status, style="yellow")
            label.append(f" ({elapsed_s:.1f}s)", style="dim")
            self._spinner.text = label
            return self._spinner

        subtitle_parts = []
        if ttft_ms is not None:
            subtitle_parts.append(f"[cyan]TTFT:[/cyan] [bold]{ttft_ms:.1f} ms[/bold]")
        subtitle_parts.append(f"[dim]{status} ({elapsed_s:.1f}s)[/dim]")
        return build_agent_response_panel(
            output_text,
            subtitle=" [dim]•[/dim] ".join(subtitle_parts),
            panel_width=get_panel_width(self._console, max_width=140),
        )


def update_memory(state: AgentState, config: RunnableConfig, *, store: BaseStore):
    """Persist the latest user/assistant turn into semantic memory."""
    user_id = config["configurable"].get("user_id", "default")
    namespace = (user_id, "memories")

    messages = state["messages"]
    if len(messages) >= 2:
        user_msg = messages[-2] if isinstance(messages[-2], HumanMessage) else None
        ai_msg = messages[-1] if isinstance(messages[-1], AIMessage) else None

        if user_msg and ai_msg:
            user_text = extract_text_content(user_msg.content)
            ai_text = extract_text_content(ai_msg.content)
            memory_id = str(uuid.uuid4())
            memory_content = {
                "memory": f"User asked: {user_text} | Assistant responded: {ai_text[:200]}...",
                "context": "conversation",
                "user_query": user_text,
                "ai_response": ai_text,
                "timestamp": str(uuid.uuid4()),
            }
            store.put(
                namespace,
                memory_id,
                memory_content,
                index=["memory", "context", "user_query"],
            )

    return state


def retrieve_and_enhance_context(
    state: AgentState, config: RunnableConfig, *, store: BaseStore
):
    """Retrieve relevant semantic memories and prepend them to the latest user message."""
    user_id = config["configurable"].get("user_id", "default")
    namespace = (user_id, "memories")

    latest_message = state["messages"][-1]
    if isinstance(latest_message, HumanMessage):
        query = extract_text_content(latest_message.content)
        memories = store.search(namespace, query=query, limit=5)

        if memories:
            memory_context = [
                f"Previous context: {memory.value.get('memory', '')}"
                for memory in memories
            ]
            context_info = "\n".join(memory_context)
            enhanced_query = (
                f"Based on our previous conversations:\n{context_info}\n\n"
                f"Current question: {query}\n\n"
                "Please respond considering our conversation history and any relevant context from previous interactions."
            )
            enhanced_messages = state["messages"][:-1] + [
                HumanMessage(content=enhanced_query)
            ]
            return {"messages": enhanced_messages}

    return state


def build_semantic_graph(
    *,
    tools: Optional[List] = None,
    model_name: str = DEFAULT_MODEL,
    store: BaseStore = semantic_memory_store,
):
    """Compile a LangGraph ReAct + semantic-memory agent graph."""
    active_tools = tools if tools is not None else get_all_tools()

    def enhanced_tool_calling_llm(
        state: AgentState, config: RunnableConfig, *, store: BaseStore
    ):
        enhanced_state = retrieve_and_enhance_context(state, config, store=store)
        messages = [
            msg
            for msg in enhanced_state["messages"]
            if not (
                isinstance(msg, SystemMessage) or getattr(msg, "role", None) == "system"
            )
        ]
        messages = [SystemMessage(content=build_system_prompt())] + messages
        llm_with_tool = get_gemini_model(model=model_name).bind_tools(active_tools)
        response: Optional[AIMessageChunk] = None
        for chunk in llm_with_tool.stream(messages):
            if not isinstance(chunk, AIMessageChunk):
                raise TypeError("Gemini stream returned a non-AI message chunk.")
            if response is None:
                response = chunk
            else:
                combined = response + chunk
                if not isinstance(combined, AIMessageChunk):
                    raise TypeError("Gemini stream returned an incompatible message.")
                response = combined
        if response is None:
            raise RuntimeError("Gemini returned no response chunks.")
        return {"messages": [response]}

    builder = StateGraph(AgentState)  # type: ignore
    builder.add_node("enhanced_llm", enhanced_tool_calling_llm)
    builder.add_node("update_memory", update_memory)
    builder.add_node("tools", ToolNode(active_tools))
    builder.add_edge(START, "enhanced_llm")
    builder.add_conditional_edges(
        "enhanced_llm", tools_condition, {"tools": "tools", "__end__": "update_memory"}
    )
    builder.add_edge("tools", "enhanced_llm")
    builder.add_edge("update_memory", END)

    return builder.compile(checkpointer=InMemorySaver(), store=store)


semantic_graph = build_semantic_graph()


def run_agent_with_memory(
    query: str,
    user_id: str = "default",
    thread_id: Optional[str] = None,
    graph=None,
) -> Optional[ResponseMetrics]:
    """Run the agent graph, stream output live, and show TTFT (ms) + TPS via Rich."""
    if thread_id is None:
        thread_id = str(uuid.uuid4())

    active_graph = graph if graph is not None else semantic_graph
    tracker = _ResponseTracker(turn_start=_now())
    config = {
        "configurable": {"thread_id": thread_id, "user_id": user_id},
        "recursion_limit": 100,
        "callbacks": [tracker],
    }

    output_buffer = ""
    last_msg_id: Optional[str] = None
    fallback_first_text_at: Optional[float] = None
    fallback_last_text_at: Optional[float] = None
    fallback_tokens = 0
    active_console = _active_console()
    live_display = _AgentLiveDisplay(tracker, active_console)

    with Live(
        live_display,
        console=active_console,
        transient=True,
        refresh_per_second=12,
        vertical_overflow="ellipsis",
    ) as live:
        tracker.set_shell_command_handler(
            lambda cmd, shell_label, cwd: print_shell_command(
                cmd,
                shell_label=shell_label,
                cwd=cwd,
                target_console=live.console,
            )
        )
        try:
            for chunk, metadata in active_graph.stream(
                {"messages": [HumanMessage(content=query)]},
                config=config,
                stream_mode="messages",
            ):
                node = (
                    metadata.get("langgraph_node")
                    if isinstance(metadata, dict)
                    else None
                )
                if node == "update_memory" or not isinstance(chunk, AIMessage):
                    continue

                fallback_tokens += _extract_output_tokens(chunk)
                text = extract_text_content(chunk.content)
                if not text:
                    continue

                now = _now()
                if fallback_first_text_at is None:
                    fallback_first_text_at = now
                fallback_last_text_at = now

                msg_id = str(getattr(chunk, "id", None) or "__default__")
                if (
                    output_buffer
                    and last_msg_id is not None
                    and msg_id != last_msg_id
                    and not output_buffer.endswith(("\n", " "))
                    and not text.startswith(("\n", " "))
                ):
                    output_buffer += "\n\n"
                last_msg_id = msg_id
                output_buffer += text

                tracker.set_stream_progress(output_buffer, fallback_first_text_at)
                live.refresh()
        finally:
            tracker.set_shell_command_handler(None)

    metrics = tracker.finalize(
        output_buffer,
        fallback_first_text_at=fallback_first_text_at,
        fallback_last_text_at=fallback_last_text_at,
        fallback_tokens=fallback_tokens,
    )

    if output_buffer.strip():
        print_agent_response(output_buffer.strip(), metrics=metrics)
    elif metrics is not None:
        print_response_metrics(metrics)

    return metrics


def search_memories(user_id: str, query: str, limit: int = 5) -> None:
    """Search memories for a specific user."""
    active_console = _active_console()
    namespace = (user_id, "memories")
    with active_console.status("[cyan]Searching semantic memories...[/cyan]"):
        memories = semantic_memory_store.search(namespace, query=query, limit=limit)

    if not memories:
        show_info(f"No memories found matching '{query}'.")
        return

    table = Table(
        title=f"[bold orange1]Memories for '{query}' ({len(memories)})[/bold orange1]",
        border_style="orange1",
        show_lines=True,
    )
    table.add_column("#", style="dim", justify="right", width=4)
    table.add_column("Memory", style="white")
    table.add_column("Context", style="cyan", width=16)
    table.add_column("Created", style="dim", width=20)
    for i, memory in enumerate(memories, 1):
        memory_data = memory.value
        table.add_row(
            str(i),
            str(memory_data.get("memory", "N/A")),
            str(memory_data.get("context", "N/A")),
            str(memory.created_at),
        )
    active_console.print(table)
