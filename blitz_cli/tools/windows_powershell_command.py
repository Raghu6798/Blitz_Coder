"""Compatibility wrapper for `blitzcoder.tools.run_persistent_shell`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.execution import (  # noqa: E402
    ps,
    run_persistent_shell,
    windows_powershell_command,
)

__all__ = ["ps", "run_persistent_shell", "windows_powershell_command"]
