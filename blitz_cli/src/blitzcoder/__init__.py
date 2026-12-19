"""
BlitzCoder - AI-Powered Development Assistant

A comprehensive AI-powered development assistant that helps with code generation,
refactoring, project scaffolding, and development tasks.
"""

from __future__ import annotations

import importlib

from blitzcoder.platform_utils import suppress_noisy_ml_logs

suppress_noisy_ml_logs()

__version__ = "1.0.509"
__author__ = "BlitzCoder Team"
__author_email__ = "raghunandanerukulla@gmail.com"
__description__ = "AI-Powered Development Assistant"
__url__ = "https://github.com/Raghu6798/Blitz_Coder"
__license__ = "MIT"
__keywords__ = ["ai", "code-generation", "development", "assistant", "cli"]

__all__ = [
    "cli",
    "__version__",
    "__author__",
    "__description__",
]


def __getattr__(name: str):
    if name == "cli":
        return importlib.import_module("blitzcoder.cli")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
