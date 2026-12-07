# SPDX-FileCopyrightText: 2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""模型许可矩阵与商用模式闸门（TTS-01）。

矩阵只描述**本仓接入的引擎/权重**，不替代上游许可证原文。任何字段变更都要
同步 ``docs/MODEL_LICENSE_MATRIX.md`` 与 ``docs/model-cards/*.yaml``。
"""

from __future__ import annotations

import os
from typing import Any

#: 许可矩阵版本；商用模式/前端提示变更时递增。
LICENSE_MATRIX_VERSION = "2026-12-05.1"

#: 每个引擎的许可事实。commercial_allowed 表示“无需额外书面授权即可商用”，
#: 而不是“代码许可证允许商用”。
ENGINE_LICENSES: dict[str, dict[str, Any]] = {
    "voxcpm2": {
        "license": "Apache-2.0",
        "commercial_allowed": True,
        "requires_written_permission": False,
        "source": "https://github.com/OpenBMB/VoxCPM",
        "note": "代码与权重均为 Apache-2.0；仍需自行核实第三方依赖。",
    },
    "indextts2": {
        "license": "bilibili Model Use License",
        "commercial_allowed": False,
        "requires_written_permission": True,
        "source": "https://github.com/index-tts/index-tts",
        "note": "IndexTTS 2.5；商用须事先向 bilibili 登记并取得书面授权。",
    },
    "indextts20": {
        "license": "bilibili Model Use License",
        "commercial_allowed": False,
        "requires_written_permission": True,
        "source": "https://github.com/index-tts/index-tts",
        "note": "IndexTTS 2.0；商用须事先向 bilibili 登记并取得书面授权。",
    },
    "voicebox": {
        "license": "MIT",
        "commercial_allowed": True,
        "requires_written_permission": False,
        "source": "https://github.com/facebookresearch/voicebox",
        "note": "仅限本仓已核对的权重目录；替换权重需重新核对。",
    },
    "step-audio-editx": {
        "license": "Apache-2.0",
        "commercial_allowed": True,
        "requires_written_permission": False,
        "source": "https://github.com/stepfun-ai/Step-Audio-EditX",
        "note": "以仓库内模型卡为准。",
    },
    "edge-tts": {
        "license": "LGPL-3.0（客户端库）+ 微软在线服务条款",
        "commercial_allowed": False,
        "requires_written_permission": False,
        "source": "https://github.com/rany2/edge-tts",
        "note": "在线服务无商用 SLA；商用前须自行核实微软条款，故默认不纳入商用模式。",
    },
    "breeze-tts2": {
        "license": "BreezeBlue Research and Non-Commercial License",
        "commercial_allowed": False,
        "requires_written_permission": True,
        "source": "https://huggingface.co/BreezeBlue/Breeze-TTS-2",
        "note": "模型权重、衍生模型与自托管输出仅限研究/非商用；推理源码为 Apache-2.0。",
    },
}


def commercial_mode_enabled() -> bool:
    """商用模式开关；默认关闭，设置 ``TTS_COMMERCIAL_MODE=1`` 开启。"""
    return os.environ.get("TTS_COMMERCIAL_MODE", "").strip().lower() in ("1", "true", "yes", "on")


def license_for(engine_id: str) -> dict[str, Any]:
    """返回引擎许可信息；未知引擎按“未登记、不可商用”处理。"""
    info = ENGINE_LICENSES.get(engine_id)
    if info is None:
        return {
            "license": "未登记",
            "commercial_allowed": False,
            "requires_written_permission": True,
            "source": "",
            "note": "未在本仓许可矩阵登记，商用前必须补充核对。",
        }
    return {**info, "matrix_version": LICENSE_MATRIX_VERSION}


def commercial_allowed(engine_id: str) -> bool:
    return bool(license_for(engine_id)["commercial_allowed"])


def filter_engine_ids(engine_ids: list[str]) -> tuple[list[str], list[str]]:
    """商用模式下返回 ``(可见引擎, 被隐藏引擎)``；非商用模式全部可见。"""
    if not commercial_mode_enabled():
        return list(engine_ids), []
    visible = [name for name in engine_ids if commercial_allowed(name)]
    hidden = [name for name in engine_ids if not commercial_allowed(name)]
    return visible, hidden
