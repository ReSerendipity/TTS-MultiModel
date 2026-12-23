# SPDX-FileCopyrightText: Copyright (c) 2024-2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""阶段 6 F4 收口回归：config.yaml 各引擎 vram_gb 经 pydantic 校验落库。

早期记录：无本地权重的 CPU 引擎 vram_gb=0.0 曾被 pydantic 判非法（gt=0），
配置加载直接中断；修复后字段约束为 ge=0，本测试守住配置可解析性。
"""

from __future__ import annotations


def test_config_yaml_fully_parsed_no_fallback() -> None:
    """config.yaml 解析后 engines 字典完整，本地引擎 vram_gb 均 > 0。"""
    from integrated_app.config import get_config

    cfg = get_config().pydantic_config
    engines = cfg.models.engines
    assert "voxcpm2" in engines
    assert engines["voxcpm2"].vram_gb > 0
    for engine in engines.values():
        assert engine.vram_gb >= 0.0
