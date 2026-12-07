#!/usr/bin/env python3
"""TTS-04：capability-driven 参数 schema。

前端/第三方只按 ``/api/engines/capabilities`` 返回的 ``parameters`` 渲染表单，
不再为「引擎 × 参数」组合硬编码所有格子。不支持的参数明确给出 ``reason``，
而不是静默禁用或提交后报错。
"""

from __future__ import annotations

from typing import Any

#: 参数定义；``features`` 为空表示所有引擎通用。
PARAMETERS: dict[str, dict[str, Any]] = {
    "text": {"type": "string", "required": True, "features": [], "description": "待合成文本"},
    "language": {"type": "string", "required": False, "features": [], "default": "zh"},
    "speed": {"type": "number", "minimum": 0.5, "maximum": 2.0, "default": 1.0, "features": []},
    "ref_audio": {"type": "file", "required": True, "features": ["clone", "ultimate", "voice_conversion"]},
    "ref_text": {"type": "string", "required": False, "features": ["clone", "ultimate"]},
    "prompt": {"type": "string", "required": False, "features": ["prompt", "voice_design"]},
    "emotion": {"type": "string", "required": False, "features": ["emotion_control"]},
    "duration_ratio": {"type": "number", "minimum": 0.5, "maximum": 2.0, "features": ["duration_control"]},
    "lora_path": {"type": "string", "required": False, "features": ["lora"], "experimental": True},
    "chunk_size": {"type": "integer", "minimum": 1, "default": 1, "features": ["streaming"]},
    "instruction": {"type": "string", "required": False, "features": ["style_control", "audio_editing"]},
    "output_format": {"type": "string", "enum": ["wav", "mp3"], "default": "wav", "features": []},
}


def parameters_for(features: list[str]) -> list[dict[str, Any]]:
    supported = set(features)
    result = []
    for name, spec in PARAMETERS.items():
        required_features = spec.get("features") or []
        enabled = not required_features or bool(supported.intersection(required_features))
        item = {"name": name, **{k: v for k, v in spec.items() if k != "features"}, "enabled": enabled}
        if not enabled:
            item["reason"] = f"引擎未声明能力: {', '.join(required_features)}"
        result.append(item)
    return result


def unsupported_features(features: list[str]) -> dict[str, str]:
    """把常见能力映射为可读的不可用原因。"""
    known = {
        "voice_design": "该引擎不支持纯文本音色设计",
        "clone": "该引擎不支持零样本音色克隆",
        "streaming": "该引擎不支持流式合成",
        "lora": "该引擎不支持 LoRA（实验特性）",
        "emotion_control": "该引擎不支持情绪控制",
    }
    return {key: reason for key, reason in known.items() if key not in set(features)}
