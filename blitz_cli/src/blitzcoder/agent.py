"""LangGraph agent graph, semantic memory store, and execution helpers."""

from __future__ import annotations

import uuid
from typing import List, Optional

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    SystemMessage,
)
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore
from rich.progress import BarColumn, Progress, SpinnerColumn, TimeElapsedColumn

from blitzcoder.common import LazyHuggingFaceEmbeddings, extract_text_content
from blitzcoder.llm import DEFAULT_MODEL, get_gemini_model
from blitzcoder.prompts import build_system_prompt
from blitzcoder.tools import get_all_tools
from blitzcoder.ui import console, print_agent_response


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
) -> None:
    """Run the compiled agent graph with semantic memory and display formatted output."""
    if thread_id is None:
        thread_id = str(uuid.uuid4())

    active_graph = graph if graph is not None else semantic_graph
    config = {
        "configurable": {"thread_id": thread_id, "user_id": user_id},
        "recursion_limit": 100,
    }
    output_buffer = ""

    with Progress(
        SpinnerColumn(),
        "[progress.description]{task.description}",
        BarColumn(),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("[cyan]Initializing AI agent...", total=None)
        progress.update(
            task, description="[yellow]Preparing context and waiting for Gemini..."
        )

        for chunk, _metadata in active_graph.stream(
            {"messages": [HumanMessage(content=query)]},
            config=config,
            stream_mode="messages",
        ):
            if isinstance(chunk, AIMessage) and chunk.content:
                if not output_buffer:
                    progress.update(task, description="[green]Receiving AI response...")
                output_buffer += extract_text_content(chunk.content)

        progress.stop()

    if output_buffer.strip():
        print_agent_response(output_buffer.strip())


def search_memories(user_id: str, query: str, limit: int = 5) -> None:
    """Search memories for a specific user."""
    namespace = (user_id, "memories")
    with Progress(
        SpinnerColumn(),
        "[progress.description]{task.description}",
        BarColumn(),
        TimeElapsedColumn(),
        console=console,
    ):
        memories = semantic_memory_store.search(namespace, query=query, limit=limit)

    print(f"\nFound {len(memories)} relevant memories for query: '{query}'")
    for i, memory in enumerate(memories, 1):
        memory_data = memory.value
        print(f"\nMemory {i}:")
        print(f"Content: {memory_data.get('memory', 'N/A')}")
        print(f"Context: {memory_data.get('context', 'N/A')}")
        print(f"Created: {memory.created_at}")
