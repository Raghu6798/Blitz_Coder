"""Cross-platform OS, shell, subprocess, path, and terminal helpers for BlitzCoder."""

from __future__ import annotations

import atexit
import logging
import os
import platform
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, List, Optional, Sequence, Tuple, Union

_POSIX_COMPAT_SHELLS = {"bash", "zsh", "sh", "dash", "ksh"}


@dataclass(frozen=True)
class ShellSpec:
    """Resolved interactive/persistent shell command specification."""

    executable: str
    args: Tuple[str, ...]
    family: str  # "powershell", "cmd", or "posix"


def get_os_name() -> str:
    """Return a normalized human-friendly OS name ('Windows', 'macOS', or 'Linux'/etc.)."""
    system = platform.system()
    if system == "Darwin":
        return "macOS"
    return system or os.name


def is_windows() -> bool:
    """Return True when running on Windows."""
    return os.name == "nt" or platform.system() == "Windows"


def resolve_shell_spec() -> ShellSpec:
    """Resolve the best available local persistent shell for the current OS."""
    if is_windows():
        ps_exe = shutil.which("powershell.exe") or shutil.which("pwsh")
        if ps_exe:
            return ShellSpec(
                executable=ps_exe,
                args=(ps_exe, "-NoLogo", "-NoExit", "-Command", "-"),
                family="powershell",
            )
        comspec = os.environ.get("COMSPEC") or shutil.which("cmd.exe") or "cmd.exe"
        return ShellSpec(
            executable=comspec,
            args=(comspec, "/Q"),
            family="cmd",
        )

    env_shell = os.environ.get("SHELL", "").strip()
    if env_shell:
        base = os.path.basename(env_shell)
        if base in _POSIX_COMPAT_SHELLS:
            resolved = shutil.which(env_shell) or (
                env_shell if os.path.isfile(env_shell) else None
            )
            if resolved:
                return ShellSpec(executable=resolved, args=(resolved,), family="posix")

    for candidate in ("bash", "zsh", "sh"):
        resolved = shutil.which(candidate)
        if resolved:
            return ShellSpec(executable=resolved, args=(resolved,), family="posix")

    return ShellSpec(executable="/bin/sh", args=("/bin/sh",), family="posix")


def get_os_context_prompt() -> str:
    """Build an OS/shell runtime context snippet for the agent system prompt."""
    spec = resolve_shell_spec()
    os_name = get_os_name()
    shell_label = (
        f"PowerShell ({os.path.basename(spec.executable)})"
        if spec.family == "powershell"
        else os.path.basename(spec.executable)
    )
    command_shell = "cmd.exe" if is_windows() else "/bin/sh"
    return (
        f"Runtime Environment:\n"
        f"- Operating System: {os_name} ({platform.platform()})\n"
        f"- Python Executable: {sys.executable}\n"
        f"- Persistent Shell (`run_persistent_shell`): {shell_label} ({spec.family})\n"
        f"- One-off Shell (`run_shell_commands`): {command_shell}\n"
        f"- Path Separator: `{os.sep}` | Current Working Directory: `{os.getcwd()}`\n"
        f"- Always generate shell commands and file paths compatible with {os_name}."
    )


def configure_utf8_console() -> None:
    """Configure UTF-8 stdio on platforms where legacy encodings (e.g. cp1252) are default."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def suppress_noisy_ml_logs() -> None:
    """Disable unused TF/Flax backends in transformers and suppress noisy ML logs."""
    os.environ.setdefault("USE_TF", "0")
    os.environ.setdefault("USE_TORCH", "1")
    os.environ.setdefault("USE_FLAX", "0")
    os.environ.setdefault("TRANSFORMERS_NO_TF", "1")
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
    os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
    os.environ.setdefault("ABSL_MIN_LOG_LEVEL", "2")
    os.environ.setdefault("GLOG_minloglevel", "2")
    os.environ.setdefault("GRPC_VERBOSITY", "ERROR")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    logging.getLogger("tensorflow").setLevel(logging.ERROR)
    logging.getLogger("tf_keras").setLevel(logging.ERROR)
    logging.getLogger("absl").setLevel(logging.ERROR)
    warnings.filterwarnings(
        "ignore",
        message=r".*sparse_softmax_cross_entropy.*deprecated.*",
    )


def get_panel_width(console, max_width: int = 140) -> int:
    """Clamp panel width to fit the current terminal width across OS consoles."""
    term_width = getattr(console, "width", max_width) or max_width
    return max(40, min(max_width, term_width))


def safe_relpath(
    path: Union[str, os.PathLike], base: Optional[Union[str, os.PathLike]] = None
) -> str:
    """Return path relative to `base` (defaults to cwd), falling back to abspath on cross-drive paths."""
    target = os.fspath(path)
    anchor = os.fspath(base) if base is not None else os.getcwd()
    try:
        return os.path.relpath(target, anchor)
    except ValueError:
        return os.path.abspath(target)


def normalize_path(path: str) -> str:
    """Expand user home (`~`) and normalize separators for the host OS."""
    return os.path.normpath(os.path.expanduser(path))


def path_to_file_uri(path: str) -> str:
    """Convert a local filesystem path to a standards-compliant file:// URI on any OS."""
    return Path(os.path.abspath(os.path.expanduser(path))).as_uri()


def resolve_uvicorn_command(
    app_path: str, host: str, port: int, reload: bool
) -> List[str]:
    """Build a cross-platform command to launch uvicorn using the active Python environment."""
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        app_path,
        "--host",
        host,
        "--port",
        str(port),
    ]
    if reload:
        cmd.append("--reload")
    return cmd


def _terminate_process_tree(process: subprocess.Popen[Any]) -> None:
    """Terminate a process and any child processes it spawned across Windows, macOS, and Linux."""
    if process.poll() is not None:
        return

    if is_windows():
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
        except Exception:
            pass
        if process.poll() is None:
            try:
                process.kill()
            except Exception:
                pass
        return

    getpgid = getattr(os, "getpgid", None)
    killpg = getattr(os, "killpg", None)
    if callable(getpgid) and callable(killpg):
        try:
            pgid = getpgid(process.pid)
            killpg(pgid, signal.SIGTERM)
            try:
                process.wait(timeout=3)
                return
            except subprocess.TimeoutExpired:
                sigkill = getattr(signal, "SIGKILL", None)
                if sigkill is not None:
                    killpg(pgid, sigkill)
                    return
        except Exception:
            pass

    try:
        process.terminate()
        process.wait(timeout=3)
    except Exception:
        try:
            process.kill()
        except Exception:
            pass


def _spawn_text_process(
    command: Union[str, Sequence[str]],
    *,
    shell: bool = False,
    cwd: Optional[str] = None,
    stdin: Optional[int] = None,
) -> subprocess.Popen[str]:
    """Spawn a UTF-8 line-buffered subprocess configured for cross-platform streaming."""
    return subprocess.Popen(  # nosemgrep
        command,
        shell=shell,
        cwd=cwd,
        stdin=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        start_new_session=not is_windows(),
    )


def run_streaming_command(
    command: Union[str, Sequence[str]],
    *,
    shell: bool = False,
    cwd: Optional[str] = None,
    timeout: Optional[int] = 60,
    max_lines: Optional[int] = None,
    on_line: Optional[Callable[[str], None]] = None,
) -> Tuple[List[str], int, bool]:
    """
    Execute a command cross-platform, stream UTF-8 output lines, and handle timeouts/max_lines.

    Returns:
        (lines, return_code, timed_out)
    """
    process = _spawn_text_process(
        command,
        shell=shell,
        cwd=normalize_path(cwd) if cwd else None,
    )
    logs: List[str] = []
    stop_event = threading.Event()

    def read_logs() -> None:
        assert process.stdout is not None
        try:
            for line in process.stdout:
                logs.append(line)
                if on_line is not None:
                    on_line(line)
                if max_lines is not None and len(logs) >= max_lines:
                    stop_event.set()
                    _terminate_process_tree(process)
                    break
        except Exception:
            pass
        finally:
            try:
                process.stdout.close()
            except Exception:
                pass

    reader = threading.Thread(target=read_logs, daemon=True)
    reader.start()

    timed_out = False
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _terminate_process_tree(process)
        try:
            process.wait(timeout=3)
        except Exception:
            pass

    reader.join(timeout=2)
    return logs, process.returncode if process.returncode is not None else -1, timed_out


class PersistentShell:
    """
    OS-agnostic persistent shell session with lazy startup, unique markers, and timeouts.

    Uses PowerShell (or cmd.exe fallback) on Windows, and bash/zsh/sh on macOS and Linux.
    """

    def __init__(self, shell_spec: Optional[ShellSpec] = None) -> None:
        self._spec = shell_spec or resolve_shell_spec()
        self.process: Optional[subprocess.Popen[str]] = None
        self._line_queue: queue.Queue[Optional[str]] = queue.Queue()
        self._reader_thread: Optional[threading.Thread] = None
        self.lock = threading.Lock()
        self._initialized_utf8 = False
        atexit.register(self.close)

    @property
    def shell_family(self) -> str:
        return self._spec.family

    @property
    def shell_executable(self) -> str:
        return self._spec.executable

    def _start_locked(self) -> None:
        if self.process is not None and self.process.poll() is None:
            return

        self._line_queue = queue.Queue()
        self.process = _spawn_text_process(self._spec.args, stdin=subprocess.PIPE)
        self._initialized_utf8 = False

        def _pump_stdout(
            proc: subprocess.Popen[str], q: queue.Queue[Optional[str]]
        ) -> None:
            assert proc.stdout is not None
            try:
                for line in proc.stdout:
                    q.put(line)
            except Exception:
                pass
            finally:
                q.put(None)

        self._reader_thread = threading.Thread(
            target=_pump_stdout, args=(self.process, self._line_queue), daemon=True
        )
        self._reader_thread.start()

        if self._spec.family == "powershell":
            # Ensure UTF-8 output from PowerShell and flush any initial banner lines.
            self._run_locked(
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8",
                timeout=10,
                discard_before_marker=False,
            )
            self._initialized_utf8 = True
        elif self._spec.family == "posix":
            # Flush any startup noise from shell rc files on macOS/Linux.
            self._run_locked(":", timeout=10, discard_before_marker=False)

    def _format_marker_command(self, command: str, marker: str) -> str:
        if self._spec.family == "powershell":
            return f"{command}\nWrite-Output '{marker}'\n"
        if self._spec.family == "cmd":
            return f"{command}\r\necho {marker}\r\n"
        return f"{command}\nprintf '%s\\n' '{marker}'\n"

    def _drain_pending_lines(self) -> None:
        while True:
            try:
                self._line_queue.get_nowait()
            except queue.Empty:
                break

    def _run_locked(
        self, command: str, timeout: int = 30, discard_before_marker: bool = True
    ) -> str:
        assert self.process is not None and self.process.stdin is not None
        if discard_before_marker:
            self._drain_pending_lines()

        marker = f"__BLITZ_END_{uuid.uuid4().hex}__"
        payload = self._format_marker_command(command, marker)
        self.process.stdin.write(payload)
        self.process.stdin.flush()

        output_lines: List[str] = []
        deadline = time.monotonic() + max(1, timeout)

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                partial = "".join(output_lines)
                self._close_locked()
                return f"{partial}\n[Timeout after {timeout}s; shell session reset.]".strip()
            try:
                line = self._line_queue.get(timeout=remaining)
            except queue.Empty:
                partial = "".join(output_lines)
                self._close_locked()
                return f"{partial}\n[Timeout after {timeout}s; shell session reset.]".strip()

            if line is None:
                # Shell process exited (e.g., user ran `exit`).
                self.process = None
                return "".join(output_lines)
            if marker in line:
                break
            output_lines.append(line)

        return "".join(output_lines)

    def run_command(self, command: str, timeout: int = 30) -> str:
        """Execute a command in the persistent shell and return stdout/stderr output."""
        with self.lock:
            self._start_locked()
            try:
                return self._run_locked(command, timeout=timeout)
            except BrokenPipeError:
                self._close_locked()
                self._start_locked()
                return self._run_locked(command, timeout=timeout)

    def _close_locked(self) -> None:
        proc = self.process
        self.process = None
        if proc is None:
            return
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.write("exit\n")
                proc.stdin.flush()
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=2)
        except Exception:
            _terminate_process_tree(proc)

    def close(self) -> None:
        """Terminate the persistent shell process cleanly."""
        with self.lock:
            self._close_locked()
