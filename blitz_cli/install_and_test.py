#!/usr/bin/env python3
"""Cross-platform installation and smoke-test script for BlitzCoder."""

import shutil
import subprocess
import sys
from pathlib import Path


def run_step(args, description: str) -> bool:
    """Run a subprocess command safely without shell=True across Windows, macOS, and Linux."""
    print(f"\n🔄 {description}...")
    try:
        result = subprocess.run(
            args,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        print(f"✅ {description} completed successfully")
        if result.stdout:
            print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ {description} failed:")
        if e.stdout:
            print(e.stdout)
        if e.stderr:
            print(f"Error: {e.stderr}")
        return False


def main() -> bool:
    print("🚀 BlitzCoder Package Installation and Testing")
    print("=" * 50)

    repo_root = Path(__file__).resolve().parent

    if not run_step(
        [sys.executable, "-m", "pip", "install", "-e", str(repo_root)],
        "Installing BlitzCoder package in development mode",
    ):
        print("❌ Installation failed. Please check the error messages above.")
        return False

    cli_bin = shutil.which("blitzcoder")
    base_cmd = (
        [cli_bin]
        if cli_bin
        else [sys.executable, str(repo_root / "scripts" / "blitzcoder")]
    )

    if not run_step([*base_cmd, "--help"], "Testing blitzcoder --help"):
        return False

    if not run_step([*base_cmd, "chat", "--help"], "Testing blitzcoder chat --help"):
        return False

    if not run_step(
        [*base_cmd, "search-memories", "--help"],
        "Testing blitzcoder search-memories --help",
    ):
        return False

    print("\n🎉 All tests passed! Your BlitzCoder package is ready to use.")
    print("\n📝 Usage examples:")
    print("  blitzcoder chat --google-api-key YOUR_API_KEY")
    print(
        "  blitzcoder search-memories --query 'your search query' --google-api-key YOUR_API_KEY"
    )
    print("  blitzcoder --help")
    return True


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
