"""Compatibility wrapper for `blitzcoder.tools.agent_refactor_code`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.scaffolding import agent_refactor_code  # noqa: E402

__all__ = ["agent_refactor_code"]
