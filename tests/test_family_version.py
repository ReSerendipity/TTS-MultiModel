import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from family_version import check_repository  # noqa: E402


def test_version_json_matches_package_shell_and_installer():
    check = check_repository(ROOT)
    assert check.ok, [item.to_dict() for item in check.errors]
