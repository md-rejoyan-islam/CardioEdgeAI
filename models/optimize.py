#!/usr/bin/env python3
"""Optimize every model inside models/trained_models/ into models/optimized_models/.

Delegates to tools/optimize_models.py using the project's .venv Python so it
can be run directly from anywhere (`python3 models/optimize.py` or `./models/optimize.py`).
"""
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
VENV_PY = REPO / ".venv" / "bin" / "python"
SCRIPT = REPO / "tools" / "optimize_models.py"


def main() -> int:
    py = VENV_PY if VENV_PY.is_file() else Path(sys.executable)
    return subprocess.run([str(py), "-I", str(SCRIPT), *sys.argv[1:]], cwd=REPO).returncode


if __name__ == "__main__":
    raise SystemExit(main())
