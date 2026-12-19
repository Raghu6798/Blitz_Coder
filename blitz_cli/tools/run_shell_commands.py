"""Compatibility wrapper for `blitzcoder.tools.run_shell_commands`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.execution import run_shell_commands  # noqa: E402

__all__ = ["run_shell_commands"]
