# SPDX-FileCopyrightText: Copyright (c) 2024-2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS-03：transformers 4.52.1 符号回填门面。

原 2,732 行模块拆为：

- ``t452_common``：pre-stub、日志、``_ensure_module``、公共导入
- ``t452_modeling``：prune/Conv1D/heads
- ``t452_constraints``：Constraint/Disjunctive 约束
- ``t452_beam``：BeamHypotheses/BeamScorer/BeamSearchScorer
- ``t452_constrained``：ConstrainedBeamSearchScorer
- ``t452_processors``：Hamming、hub/torch 探测、device map、custom save
- ``t452_trie``：Trie/ExtensionsTrie
- ``t452_install``：``_install_all`` 与 GPT2/BigVGAN 补丁

``install()`` 仍从本模块导出，调用方无需改动。
"""

from __future__ import annotations

from .t452_common import *  # noqa: F401,F403
from .t452_common import _ensure_module  # noqa: F401
from .t452_modeling import (
    prune_linear_layer,
    Conv1D,
    prune_conv1d_layer,
    prune_layer,
    find_pruneable_heads_and_indices,
    isin_mps_friendly,
)
from .t452_constraints import (
    Constraint,
    PhrasalConstraint,
    DisjunctiveTrie,
    DisjunctiveConstraint,
    ConstraintListState,
)
from .t452_beam import (
    BeamHypotheses,
    BeamScorer,
    BeamSearchScorer,
)
from .t452_constrained import (
    ConstrainedBeamSearchScorer,
)
from .t452_processors import (
    HammingDiversityLogitsProcessor,
    is_offline_mode,
    is_remote_url,
    download_url,
    is_torch_sdpa_available,
    is_torch_npu_available,
    is_torch_mlu_available,
    is_safetensors_available,
    assert_device_map,
    get_device_map,
    get_relative_imports,
    get_relative_import_files,
    custom_object_save,
)
from .t452_trie import (
    Trie,
    ExtensionsTrie,
)
from .t452_install import (
    _install_all,
    patch_bigvgan_from_pretrained,
    _get_global_generation_defaults,
    _get_non_default_generation_parameters,
    _patch_pretrained_config_generation_params,
)

__all__ = [
    "BeamHypotheses",
    "BeamScorer",
    "BeamSearchScorer",
    "ConstrainedBeamSearchScorer",
    "Constraint",
    "ConstraintListState",
    "Conv1D",
    "DisjunctiveConstraint",
    "DisjunctiveTrie",
    "ExtensionsTrie",
    "HammingDiversityLogitsProcessor",
    "PhrasalConstraint",
    "Trie",
    "_get_global_generation_defaults",
    "_get_non_default_generation_parameters",
    "_install_all",
    "_patch_pretrained_config_generation_params",
    "assert_device_map",
    "custom_object_save",
    "download_url",
    "find_pruneable_heads_and_indices",
    "get_device_map",
    "get_relative_import_files",
    "get_relative_imports",
    "is_offline_mode",
    "is_remote_url",
    "is_safetensors_available",
    "is_torch_mlu_available",
    "is_torch_npu_available",
    "is_torch_sdpa_available",
    "isin_mps_friendly",
    "patch_bigvgan_from_pretrained",
    "prune_conv1d_layer",
    "prune_layer",
    "prune_linear_layer",
]
