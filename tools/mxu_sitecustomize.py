"""Locate the native MaaFramework bundled alongside MXU's embedded Python."""

import os
from pathlib import Path
import sys


if not os.environ.get("MAAFW_BINARY_PATH"):
    exe_dir = Path(sys.executable).resolve().parent
    python_root = exe_dir.parent if exe_dir.name == "bin" else exe_dir
    install_root = python_root.parent
    os.environ["MAAFW_BINARY_PATH"] = str(install_root / "maafw")
