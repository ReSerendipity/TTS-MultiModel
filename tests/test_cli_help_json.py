"""TTS-09：help --json 必须列出稳定命令树。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_help_json_lists_core_commands():
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "app")
    proc = subprocess.run(
        [sys.executable, "-m", "integrated_app.cli", "help", "--json"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["ok"] is True
    commands = payload["data"]["commands"]
    for name in ("generate", "model", "download", "system", "help"):
        assert name in commands
