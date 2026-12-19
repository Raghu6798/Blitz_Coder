"""Cross-platform tests for BlitzCoder CLI (Windows, macOS, and Linux/Ubuntu)."""

from __future__ import annotations

import os
import py_compile
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from click.testing import CliRunner

BLITZ_CLI_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = BLITZ_CLI_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(BLITZ_CLI_ROOT) not in sys.path:
    sys.path.insert(0, str(BLITZ_CLI_ROOT))

from blitzcoder import platform_utils  # noqa: E402
from blitzcoder.cli import cli, cli_coder  # noqa: E402
from main import graphapi  # noqa: E402


def test_case_sensitive_cli_entrypoint_exists():
    """Linux/macOS case-sensitive filesystems require exact lowercase cli_coder.py."""
    cli_dir = SRC_DIR / "blitzcoder" / "cli"
    files = {p.name for p in cli_dir.iterdir() if p.is_file()}
    assert "cli_coder.py" in files
    assert "CLI_coder.py" not in files


def test_all_python_files_compile():
    """Every Python file in blitz_cli should compile cleanly without syntax errors."""
    py_files = [
        p
        for p in BLITZ_CLI_ROOT.rglob("*.py")
        if not any(
            part in {".git", "__pycache__", ".venv", "venv", "build", "dist"}
            for part in p.parts
        )
    ]
    assert py_files
    for py_file in py_files:
        py_compile.compile(str(py_file), doraise=True)


def test_lazy_shell_and_embeddings_on_import():
    """Importing CLI/graphapi must not eagerly spawn shells or load embedding models."""
    assert cli_coder.ps.process is None
    assert graphapi.ps.process is None
    assert cli_coder.hf._client is None
    assert graphapi.hf._client is None


def test_agent_streams_and_aggregates_model_response():
    """The graph streams Gemini output and assembles it into the final message."""
    from langchain_core.messages import AIMessageChunk, HumanMessage
    from langgraph.store.memory import InMemoryStore

    from blitzcoder import agent

    class FakeModel:
        def bind_tools(self, tools):
            return self

        def stream(self, messages):
            yield AIMessageChunk(content="Hello")
            yield AIMessageChunk(content=" there!")

    graph = agent.build_semantic_graph(tools=[], store=InMemoryStore())
    with patch.object(agent, "get_gemini_model", return_value=FakeModel()):
        result = graph.invoke(
            {"messages": [HumanMessage(content="How are you?")]},
            config={"configurable": {"thread_id": "stream-test", "user_id": "test"}},
        )

    assert result["messages"][-1].content == "Hello there!"


def test_cli_import_defers_heavy_ai_sdks():
    """Importing blitzcoder.cli must not eagerly pull in heavy LLM/LangGraph SDKs."""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC_DIR)
    code = (
        "import sys; import blitzcoder.cli; "
        "heavy = [m for m in ('langchain_google_genai', 'langgraph', 'sentence_transformers') if m in sys.modules]; "
        "assert not heavy, f'Eagerly imported: {heavy}'"
    )
    res = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True
    )
    assert res.returncode == 0, res.stderr


def test_ml_startup_logs_suppressed_from_clean_env():
    """Importing blitzcoder must suppress TensorFlow/absl/oneDNN/tf_keras stderr noise."""
    env = os.environ.copy()
    for key in (
        "USE_TF",
        "USE_TORCH",
        "USE_FLAX",
        "TRANSFORMERS_NO_TF",
        "TF_CPP_MIN_LOG_LEVEL",
        "TF_ENABLE_ONEDNN_OPTS",
        "ABSL_MIN_LOG_LEVEL",
        "GLOG_minloglevel",
        "GRPC_VERBOSITY",
        "TOKENIZERS_PARALLELISM",
    ):
        env.pop(key, None)
    env["PYTHONPATH"] = str(SRC_DIR)
    code = (
        "import importlib.util, os, sys; "
        "import blitzcoder.cli; "
        "assert os.environ['USE_TF'] == '0'; "
        "assert os.environ['TRANSFORMERS_NO_TF'] == '1'; "
        "assert os.environ['TF_CPP_MIN_LOG_LEVEL'] == '2'; "
        "assert os.environ['TF_ENABLE_ONEDNN_OPTS'] == '0'; "
        "import sentence_transformers; "
        "assert 'tensorflow' not in sys.modules; "
        "importlib.util.find_spec('tf_keras') and __import__('tf_keras')"
    )
    res = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True
    )
    assert res.returncode == 0, res.stderr
    combined = res.stdout + res.stderr
    assert "absl::InitializeLog()" not in combined
    assert "TF_ENABLE_ONEDNN_OPTS" not in combined
    assert "sparse_softmax_cross_entropy" not in combined


def test_cli_help_commands():
    runner = CliRunner()
    res_root = runner.invoke(cli, ["--help"])
    assert res_root.exit_code == 0
    assert "chat" in res_root.output
    assert "search-memories" in res_root.output

    res_chat = runner.invoke(cli, ["chat", "--help"])
    assert res_chat.exit_code == 0

    res_mem = runner.invoke(cli, ["search-memories", "--help"])
    assert res_mem.exit_code == 0

    res_mem_legacy = runner.invoke(cli, ["search-memories-cli", "--help"])
    assert res_mem_legacy.exit_code == 0


def test_resolve_shell_spec_windows():
    with (
        patch.object(platform_utils, "is_windows", return_value=True),
        patch("blitzcoder.platform_utils.shutil.which") as mock_which,
    ):
        mock_which.side_effect = lambda name: (
            r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
            if name == "powershell.exe"
            else None
        )
        spec = platform_utils.resolve_shell_spec()
        assert spec.family == "powershell"
        assert spec.executable.endswith("powershell.exe")


def test_resolve_shell_spec_windows_cmd_fallback():
    with (
        patch.object(platform_utils, "is_windows", return_value=True),
        patch("blitzcoder.platform_utils.shutil.which", return_value=None),
        patch.dict(
            os.environ, {"COMSPEC": r"C:\Windows\System32\cmd.exe"}, clear=False
        ),
    ):
        spec = platform_utils.resolve_shell_spec()
        assert spec.family == "cmd"
        assert spec.executable.endswith("cmd.exe")


def test_resolve_shell_spec_macos_zsh_and_non_posix_fallback():
    with (
        patch.object(platform_utils, "is_windows", return_value=False),
        patch.dict(os.environ, {"SHELL": "/bin/zsh"}, clear=False),
        patch(
            "blitzcoder.platform_utils.shutil.which",
            side_effect=lambda x: x if x == "/bin/zsh" else None,
        ),
    ):
        spec = platform_utils.resolve_shell_spec()
        assert spec.family == "posix"
        assert spec.executable == "/bin/zsh"

    # Non-POSIX login shell (e.g. fish) should fall back to bash/zsh/sh.
    with (
        patch.object(platform_utils, "is_windows", return_value=False),
        patch.dict(os.environ, {"SHELL": "/usr/local/bin/fish"}, clear=False),
        patch(
            "blitzcoder.platform_utils.shutil.which",
            side_effect=lambda x: "/bin/bash" if x == "bash" else None,
        ),
    ):
        spec = platform_utils.resolve_shell_spec()
        assert spec.family == "posix"
        assert spec.executable == "/bin/bash"


def test_resolve_shell_spec_ubuntu_linux_fallback():
    with (
        patch.object(platform_utils, "is_windows", return_value=False),
        patch.dict(os.environ, {}, clear=True),
        patch("blitzcoder.platform_utils.shutil.which", return_value=None),
    ):
        spec = platform_utils.resolve_shell_spec()
        assert spec.family == "posix"
        assert spec.executable == "/bin/sh"


def test_os_context_prompt_labels():
    with (
        patch("blitzcoder.platform_utils.platform.system", return_value="Darwin"),
        patch.object(platform_utils, "is_windows", return_value=False),
        patch.object(
            platform_utils,
            "resolve_shell_spec",
            return_value=platform_utils.ShellSpec("/bin/zsh", ("/bin/zsh",), "posix"),
        ),
    ):
        ctx = platform_utils.get_os_context_prompt()
        assert "Operating System: macOS" in ctx
        assert "zsh" in ctx

    with (
        patch("blitzcoder.platform_utils.platform.system", return_value="Linux"),
        patch.object(platform_utils, "is_windows", return_value=False),
        patch.object(
            platform_utils,
            "resolve_shell_spec",
            return_value=platform_utils.ShellSpec("/bin/bash", ("/bin/bash",), "posix"),
        ),
    ):
        ctx = platform_utils.get_os_context_prompt()
        assert "Operating System: Linux" in ctx
        assert "bash" in ctx


def test_safe_relpath_cross_drive_fallback():
    with patch(
        "blitzcoder.platform_utils.os.path.relpath",
        side_effect=ValueError("different mounts"),
    ):
        result = platform_utils.safe_relpath("some_file.py", "other_base")
        assert os.path.isabs(result)


def test_panel_width_and_uvicorn_command():
    assert (
        platform_utils.get_panel_width(SimpleNamespace(width=80), max_width=140) == 80
    )
    assert (
        platform_utils.get_panel_width(SimpleNamespace(width=20), max_width=140) == 40
    )
    assert (
        platform_utils.get_panel_width(SimpleNamespace(width=200), max_width=140) == 140
    )

    cmd = platform_utils.resolve_uvicorn_command("app:api", "0.0.0.0", 9000, True)
    assert cmd[:4] == [sys.executable, "-m", "uvicorn", "app:api"]
    assert "--reload" in cmd


def test_persistent_shell_state_utf8_and_timeout(tmp_path):
    shell = platform_utils.PersistentShell()
    try:
        assert shell.process is None
        out1 = shell.run_command("echo blitz_hello_utf8")
        assert "blitz_hello_utf8" in out1
        assert shell.process is not None

        # Verify working directory state persists across calls.
        target = str(tmp_path).replace("'", "''")
        if shell.shell_family == "powershell":
            shell.run_command(f"Set-Location '{target}'")
            pwd_out = shell.run_command("(Get-Location).Path")
        else:
            shell.run_command(f"cd '{target}'")
            pwd_out = shell.run_command("pwd")
        assert tmp_path.name in pwd_out

        # Verify timeout recovers cleanly for subsequent commands.
        sleep_cmd = (
            "Start-Sleep -Seconds 5"
            if shell.shell_family == "powershell"
            else (
                "ping -n 6 127.0.0.1 >nul" if shell.shell_family == "cmd" else "sleep 5"
            )
        )
        timeout_out = shell.run_command(sleep_cmd, timeout=1)
        assert "Timeout" in timeout_out

        recovered_out = shell.run_command("echo recovered_ok")
        assert "recovered_ok" in recovered_out
    finally:
        shell.close()


def test_tools_execution_and_file_ops(tmp_path):
    script = tmp_path / "hello.py"
    write_msg = cli_coder.write_code_to_file.invoke(
        {"path": str(script), "code": 'def greet():\n    print("hello_utf8_✅")\n'}
    )
    assert "Successfully wrote code" in write_msg
    content = cli_coder.inspect_a_file.invoke({"path": str(script)})
    assert 'if __name__ == "__main__":' in content

    exec_out = cli_coder.execute_python_code.invoke(
        {"path": str(script), "timeout": 10}
    )
    assert "hello_utf8_" in exec_out

    # Non-Python file should not get a Python __main__ block appended.
    txt_file = tmp_path / "notes.txt"
    cli_coder.write_code_to_file.invoke(
        {"path": str(txt_file), "code": "def not_python(): pass"}
    )
    assert "__main__" not in txt_file.read_text(encoding="utf-8")

    # Tree navigation & search.
    nav = cli_coder.navigate_entire_codebase_given_path.invoke({"path": str(tmp_path)})
    assert "hello.py" in nav
    found = cli_coder.look_for_file_or_directory.invoke(
        {"name": "notes.txt", "root_path": str(tmp_path)}
    )
    assert "notes.txt" in found

    # Run one-off local shell command.
    shell_out = cli_coder.run_shell_commands.invoke(
        {"command": "echo blitz_oneoff", "cwd": str(tmp_path)}
    )
    assert "blitz_oneoff" in shell_out

    # create_or_delete_file toggles cleanly.
    temp_f = tmp_path / "sub" / "empty.txt"
    created = cli_coder.create_or_delete_file.invoke({"path": str(temp_f)})
    assert "Created empty file" in created and temp_f.exists()
    deleted = cli_coder.create_or_delete_file.invoke({"path": str(temp_f)})
    assert "Deleted file" in deleted and not temp_f.exists()


def test_shell_tool_returns_output_without_printing_it():
    from blitzcoder.tools import execution

    call_args = {}

    def fake_run_streaming_command(*args, **kwargs):
        call_args.update(kwargs)
        return ["captured output"], 0, False

    with (
        patch.object(
            execution, "run_streaming_command", side_effect=fake_run_streaming_command
        ),
        patch.object(execution, "show_info") as show_info,
    ):
        output = execution.run_shell_commands.invoke({"command": "echo hidden"})

    assert output == "captured output"
    assert "on_line" not in call_args
    show_info.assert_not_called()


def test_packaging_and_config_cross_platform():
    reqs = (BLITZ_CLI_ROOT / "requirements.txt").read_text(encoding="utf-8")
    for pkg in ("pywin32==", "win32-setctime=="):
        matching = [line for line in reqs.splitlines() if line.startswith(pkg)]
        assert matching, f"Missing {pkg} in requirements.txt"
        assert 'sys_platform == "win32"' in matching[0]

    pyproject = (BLITZ_CLI_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "blitzcoder-ai"' in pyproject
    assert 'blitzcoder = "blitzcoder.cli.cli_coder:cli"' in pyproject

    setup_py = (BLITZ_CLI_ROOT / "setup.py").read_text(encoding="utf-8")
    assert 'name="blitzcoder-ai"' in setup_py

    dockerfile = (BLITZ_CLI_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert 'ENTRYPOINT ["blitzcoder"]' in dockerfile
    assert "apt-get install -y \\\n    --no-install-recommends \\" in dockerfile
    assert "USER app" in dockerfile


def test_modular_package_structure_and_wrappers():
    """Verify modular blitzcoder submodules, thin graphapi, and tools/ wrappers stay aligned."""
    import models.embedding_model  # noqa: F401
    import observability.tracing  # noqa: F401
    from blitzcoder import agent, llm, prompts, ui
    from blitzcoder.tools import execution, filesystem, scaffolding
    from tools.execute_python_code import execute_python_code as wrapper_exec_tool
    from tools.windows_powershell_command import run_persistent_shell as wrapper_ps_tool

    assert agent.semantic_graph is cli_coder.semantic_graph
    assert (
        llm.RetryingChatGoogleGenerativeAI is cli_coder.RetryingChatGoogleGenerativeAI
    )
    assert llm.DEFAULT_MODEL == "gemini-3.1-flash-lite"
    assert prompts.build_system_prompt is cli_coder.build_system_prompt
    assert ui.show_info is cli_coder.show_info
    assert filesystem.inspect_a_file is cli_coder.inspect_a_file
    assert execution.run_persistent_shell is cli_coder.run_persistent_shell
    assert (
        scaffolding.scaffold_and_generate_files is cli_coder.scaffold_and_generate_files
    )
    assert wrapper_exec_tool is execution.execute_python_code
    assert wrapper_ps_tool is execution.run_persistent_shell
    assert graphapi.ps is execution.ps
