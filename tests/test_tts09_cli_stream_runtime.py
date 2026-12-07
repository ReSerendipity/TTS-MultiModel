"""TTS-09：CLI 流式/预加载/运行时安装/上传命令覆盖。"""

from __future__ import annotations

import argparse
import json

from app.integrated_app.cli import _build_parser, _command_tree, _runtime_install


def test_cli_tree_exposes_tts09_commands():
    tree = _command_tree(_build_parser())
    generate = tree["commands"]["generate"]["commands"]
    assert "stream" in generate
    assert "preload" in tree["commands"]["model"]["commands"]
    assert "install" in tree["commands"]["runtime"]["commands"]
    assert "upload" in tree["commands"]


def test_runtime_install_dry_run_prints_plan(capsys, tmp_path):
    parser = _build_parser()
    args = argparse.Namespace(target=str(tmp_path / "breeze"), dry_run=True)
    assert _runtime_install(args, parser) == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["status"] == "dry-run"
    assert str(tmp_path / "breeze") in payload["command"]
    assert "transformers==4.57.3" in payload["downloads"]


def test_stream_parser_accepts_tts09_flags():
    parser = _build_parser()
    args = parser.parse_args(["generate", "stream", "--text", "你好", "--segment-chars", "80"])
    assert args.generate_command == "stream"
    assert args.text == "你好"
    assert args.prefer_streaming is True
    assert args.segment_chars == 80
