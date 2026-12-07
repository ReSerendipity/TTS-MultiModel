# SPDX-FileCopyrightText: 2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""transformers 4.52.1 符号库——indextts vendored 副本依赖的旧符号回填。

indextts 的 vendored transformers 副本（transformers_generation_utils.py /
transformers_modeling_utils.py / transformers_gpt2.py / transformers_beam_search.py）
按 4.52.1 API 开发，其顶层导入在 5.20.2 下缺 18 个符号（AST 全量扫描实证）。
本模块把这些符号的 4.52.1 原始定义（Apache-2.0，HuggingFace Inc. 团队）按需
回填到对应模块，由 `indextts_tf_compat.apply()` 统一调用 `install()`。

纪律：
- 全部 `hasattr` 守卫，旧版本下自动 no-op；
- 每组标注来源版本与用途；TTF/Flax 相关大函数以 stub 抛 ImportError
  （TTS 推理路径永不触达，装齐 TF/Flax 也不该再走 5.x 的已删除通道）。
"""

from __future__ import annotations

import importlib
import importlib.machinery
import importlib.metadata
import importlib.util
import logging
import math
import os
import shutil
import sys
import tempfile
import warnings
from abc import ABC, abstractmethod
from collections import OrderedDict, UserDict
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
from urllib.parse import urlparse

import numpy as np
import torch  # noqa: F401 — 切片模块共用（nn/torch 再导出）
from packaging import version
from torch import nn  # noqa: F401 — 切片模块共用
from transformers.utils import is_torch_available

logger = logging.getLogger("tts_multimodel")

# ---- pre-stub：4.52 import_utils 的模块级状态（5.x 已移除），切片按原语义自持 ----
_torch_available = importlib.util.find_spec("torch") is not None
try:
    _torch_version = importlib.metadata.version("torch")
except importlib.metadata.PackageNotFoundError:
    _torch_version = "N/A"
_safetensors_available = importlib.util.find_spec("safetensors") is not None

# ---- pre-stub：后续块依赖的 utils 符号（先于块定义注入，官方 5.x 已移除/搬家）----
import transformers.utils as _tu_pre

if not hasattr(_tu_pre, "is_offline_mode"):

    def is_offline_mode():  # noqa: D401 - 4.52 hub.py 同名函数语义
        import huggingface_hub.constants as _hfc

        return _hfc.HF_HUB_OFFLINE

    _tu_pre.is_offline_mode = is_offline_mode


def _ensure_module(dotted):
    """官方模块存在则返回；整体被移除（如 beam_constraints）则动态创建并挂到父包。"""
    import types

    try:
        return importlib.import_module(dotted)
    except ModuleNotFoundError:
        parent, _, leaf = dotted.rpartition(".")
        parent_mod = importlib.import_module(parent) if parent else None
        mod = types.ModuleType(dotted)
        mod.__package__ = parent
        sys.modules[dotted] = mod
        if parent_mod is not None:
            setattr(parent_mod, leaf, mod)
        return mod


# ==================== pytorch_utils.py  (4.52 prune/heads 工具（5.x 随 head-pruning 废弃移除）) ====================

from transformers.utils import is_torch_greater_or_equal, logging

# 4.52.1 `utils/import_utils.py` 的模块级常量（5.x 只保留函数形式）
is_torch_greater_or_equal_than_2_4 = is_torch_greater_or_equal("2.4")

import importlib
import importlib.machinery
import importlib.metadata
import importlib.util
import sys

from transformers.utils import (
    is_offline_mode,
    logging,
)
