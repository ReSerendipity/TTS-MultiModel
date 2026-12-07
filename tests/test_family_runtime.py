import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from family_runtime import load_manifest  # noqa: E402


def test_breeze_runtime_manifest_is_valid():
    manifest = load_manifest(ROOT / "runtimes" / "breeze-tts2" / "runtime.json")
    assert manifest.engine == "breeze-tts2"
    assert manifest.project == "TTS-MultiModel"
    assert len(manifest.weights) == 7
    assert "streaming" in manifest.capabilities
