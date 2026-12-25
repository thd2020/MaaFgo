"""Exercise macOS/POSIX .command launcher interpreter selection in isolated dirs."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMMAND_NAME = "打开编队编辑器.command"


@unittest.skipIf(os.name == "nt", "POSIX .command launcher tests run on macOS/Linux")
class CommandLauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="MaaFGO Command 中文 ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "安装 目录"
        self.root.mkdir()
        self.script = self.root / COMMAND_NAME
        shutil.copy2(ROOT / COMMAND_NAME, self.script)
        self.script.chmod(0o755)
        self.entry = self.root / "agent/battle_editor/launcher.py"
        self.entry.parent.mkdir(parents=True)
        self.entry.write_text(
            "import json, sys\nprint(json.dumps({'executable': sys.executable, 'args': sys.argv[1:]}))\n",
            encoding="utf-8",
        )

    def _run(self, *args, path_env=None):
        env = dict(os.environ)
        if path_env is not None:
            env["PATH"] = path_env
        return subprocess.run(
            ["/usr/bin/env", "bash", str(self.script), *args],
            cwd=self.temp.name,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
        )

    def test_release_uses_bundled_python_and_forwards_args(self):
        (self.root / "interface.json").write_text("{}", encoding="utf-8")
        bundled_bin = self.root / "python/bin"
        bundled_bin.mkdir(parents=True)
        bundled_py = bundled_bin / "python3"
        bundled_py.symlink_to(sys.executable)

        completed = self._run("--port", "19499", "--no-browser", path_env="/usr/bin:/bin")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        payload = json.loads(completed.stdout.strip().splitlines()[-1])
        self.assertEqual(payload["args"], ["--restart", "--port", "19499", "--no-browser"])

    def test_release_missing_bundled_python_refuses_system_fallback(self):
        (self.root / "interface.json").write_text("{}", encoding="utf-8")
        completed = self._run()
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("python/bin/python3", completed.stderr)

    def test_source_checkout_prefers_dot_venv_over_path(self):
        (self.root / "assets").mkdir()
        (self.root / "assets/interface.json").write_text("{}", encoding="utf-8")
        venv_bin = self.root / ".venv/bin"
        venv_bin.mkdir(parents=True)
        venv_py = venv_bin / "python"
        venv_py.symlink_to(sys.executable)

        completed = self._run("--status")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        payload = json.loads(completed.stdout.strip().splitlines()[-1])
        self.assertEqual(payload["args"], ["--restart", "--status"])

    def test_command_script_has_lf_endings_and_executable_mode(self):
        raw = (ROOT / COMMAND_NAME).read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertTrue(raw.startswith(b"#!/usr/bin/env bash\n"))
        mode = (ROOT / COMMAND_NAME).stat().st_mode
        self.assertTrue(bool(mode & stat.S_IXUSR), "打开编队编辑器.command should be executable")


if __name__ == "__main__":
    unittest.main()
