# SPDX-FileCopyrightText: Copyright (c) 2024-2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS-03：transformers 4.52.1 符号回填拆分模块。"""

from __future__ import annotations

from .t452_common import *  # noqa: F401,F403
from .t452_common import _ensure_module  # noqa: F401
from .t452_beam import *  # noqa: F401,F403
from .t452_constraints import *  # noqa: F401,F403
from .t452_modeling import *  # noqa: F401,F403
from .t452_processors import *  # noqa: F401,F403
from .t452_trie import (  # noqa: F401
    ExtensionsTrie,
    Trie,
)

# indextts 内置 bigvgan 模块的候选路径（4.52 回填对象按序探测）
_BIGVGAN_CANDIDATES = (
    "indextts.s2mel.modules.bigvgan.bigvgan",
    "indextts.BigVGAN.bigvgan",
    "bigvgan",
)


def _install_all():
    _m_transformers_pytorch_utils = _ensure_module("transformers.pytorch_utils")
    if not hasattr(_m_transformers_pytorch_utils, "prune_linear_layer"):
        _m_transformers_pytorch_utils.prune_linear_layer = prune_linear_layer
    if not hasattr(_m_transformers_pytorch_utils, "Conv1D"):
        _m_transformers_pytorch_utils.Conv1D = Conv1D
    if not hasattr(_m_transformers_pytorch_utils, "prune_conv1d_layer"):
        _m_transformers_pytorch_utils.prune_conv1d_layer = prune_conv1d_layer
    if not hasattr(_m_transformers_pytorch_utils, "prune_layer"):
        _m_transformers_pytorch_utils.prune_layer = prune_layer
    if not hasattr(_m_transformers_pytorch_utils, "find_pruneable_heads_and_indices"):
        _m_transformers_pytorch_utils.find_pruneable_heads_and_indices = find_pruneable_heads_and_indices
    if not hasattr(_m_transformers_pytorch_utils, "isin_mps_friendly"):
        _m_transformers_pytorch_utils.isin_mps_friendly = isin_mps_friendly
    _m_transformers_generation_beam_constraints = _ensure_module("transformers.generation.beam_constraints")
    if not hasattr(_m_transformers_generation_beam_constraints, "Constraint"):
        _m_transformers_generation_beam_constraints.Constraint = Constraint
    if not hasattr(_m_transformers_generation_beam_constraints, "PhrasalConstraint"):
        _m_transformers_generation_beam_constraints.PhrasalConstraint = PhrasalConstraint
    if not hasattr(_m_transformers_generation_beam_constraints, "DisjunctiveTrie"):
        _m_transformers_generation_beam_constraints.DisjunctiveTrie = DisjunctiveTrie
    if not hasattr(_m_transformers_generation_beam_constraints, "DisjunctiveConstraint"):
        _m_transformers_generation_beam_constraints.DisjunctiveConstraint = DisjunctiveConstraint
    if not hasattr(_m_transformers_generation_beam_constraints, "ConstraintListState"):
        _m_transformers_generation_beam_constraints.ConstraintListState = ConstraintListState
    _m_transformers_generation_beam_search = _ensure_module("transformers.generation.beam_search")
    if not hasattr(_m_transformers_generation_beam_search, "BeamScorer"):
        _m_transformers_generation_beam_search.BeamScorer = BeamScorer
    if not hasattr(_m_transformers_generation_beam_search, "BeamSearchScorer"):
        _m_transformers_generation_beam_search.BeamSearchScorer = BeamSearchScorer
    if not hasattr(_m_transformers_generation_beam_search, "ConstrainedBeamSearchScorer"):
        _m_transformers_generation_beam_search.ConstrainedBeamSearchScorer = ConstrainedBeamSearchScorer
    _m_transformers_generation_logits_process = _ensure_module("transformers.generation.logits_process")
    if not hasattr(_m_transformers_generation_logits_process, "HammingDiversityLogitsProcessor"):
        _m_transformers_generation_logits_process.HammingDiversityLogitsProcessor = HammingDiversityLogitsProcessor
    _m_transformers_utils = _ensure_module("transformers.utils")
    if not hasattr(_m_transformers_utils, "is_offline_mode"):
        _m_transformers_utils.is_offline_mode = is_offline_mode
    if not hasattr(_m_transformers_utils, "is_remote_url"):
        _m_transformers_utils.is_remote_url = is_remote_url
    if not hasattr(_m_transformers_utils, "download_url"):
        _m_transformers_utils.download_url = download_url
    _m_transformers_utils = _ensure_module("transformers.utils")
    if not hasattr(_m_transformers_utils, "is_torch_sdpa_available"):
        _m_transformers_utils.is_torch_sdpa_available = is_torch_sdpa_available
    if not hasattr(_m_transformers_utils, "is_torch_npu_available"):
        _m_transformers_utils.is_torch_npu_available = is_torch_npu_available
    if not hasattr(_m_transformers_utils, "is_torch_mlu_available"):
        _m_transformers_utils.is_torch_mlu_available = is_torch_mlu_available
    if not hasattr(_m_transformers_utils, "is_safetensors_available"):
        _m_transformers_utils.is_safetensors_available = is_safetensors_available
    _m_transformers_utils_model_parallel_utils = _ensure_module("transformers.utils.model_parallel_utils")
    if not hasattr(_m_transformers_utils_model_parallel_utils, "assert_device_map"):
        _m_transformers_utils_model_parallel_utils.assert_device_map = assert_device_map
    if not hasattr(_m_transformers_utils_model_parallel_utils, "get_device_map"):
        _m_transformers_utils_model_parallel_utils.get_device_map = get_device_map
    _m_transformers_dynamic_module_utils = _ensure_module("transformers.dynamic_module_utils")
    if not hasattr(_m_transformers_dynamic_module_utils, "custom_object_save"):
        _m_transformers_dynamic_module_utils.custom_object_save = custom_object_save
    _m_transformers_tokenization_utils = _ensure_module("transformers.tokenization_utils")
    if not hasattr(_m_transformers_tokenization_utils, "Trie"):
        _m_transformers_tokenization_utils.Trie = Trie
    if not hasattr(_m_transformers_tokenization_utils, "ExtensionsTrie"):
        _m_transformers_tokenization_utils.ExtensionsTrie = ExtensionsTrie
    _m_transformers_utils = _ensure_module("transformers.utils")
    if not hasattr(_m_transformers_utils, "FLAX_WEIGHTS_NAME"):
        _m_transformers_utils.FLAX_WEIGHTS_NAME = "flax_model.msgpack"
    _m_transformers_utils = _ensure_module("transformers.utils")
    if not hasattr(_m_transformers_utils, "TF2_WEIGHTS_NAME"):
        _m_transformers_utils.TF2_WEIGHTS_NAME = "tf_model.h5"
    _m_transformers_utils = _ensure_module("transformers.utils")
    if not hasattr(_m_transformers_utils, "TF_WEIGHTS_NAME"):
        _m_transformers_utils.TF_WEIGHTS_NAME = "tf_model.h5"

    # ---- TF / Flax checkpoint 搬运函数：5.x 移除，TTS 永不触达 → stub ----
    _mf = _ensure_module("transformers.modeling_flax_pytorch_utils")
    if not hasattr(_mf, "load_flax_checkpoint_in_pytorch_model"):

        def load_flax_checkpoint_in_pytorch_model(*args, **kwargs):  # noqa: ANN001, ANN202, D401
            raise ImportError("Flax checkpoint support removed in transformers 5.x; TTS path never uses it.")

        _mf.load_flax_checkpoint_in_pytorch_model = load_flax_checkpoint_in_pytorch_model
    _mt = _ensure_module("transformers.modeling_tf_pytorch_utils")
    if not hasattr(_mt, "load_tf2_checkpoint_in_pytorch_model"):

        def load_tf2_checkpoint_in_pytorch_model(*args, **kwargs):  # noqa: ANN001, ANN202, D401
            raise ImportError("TF2 checkpoint support removed in transformers 5.x; TTS path never uses it.")

        _mt.load_tf2_checkpoint_in_pytorch_model = load_tf2_checkpoint_in_pytorch_model


def patch_bigvgan_from_pretrained() -> bool:
    """给 indextts 内置 bigvgan 的 ``_from_pretrained`` 补上 5.x 不再传的两个 kwarg。

    须在 ``indextts`` 推理模块导入之后调用（那时 bigvgan 才在 sys.modules）。
    返回是否真的打了补丁（失败不静默：调用方会在加载失败时看到日志）。
    """
    import importlib
    import inspect

    for mod_name in _BIGVGAN_CANDIDATES:
        try:
            mod = importlib.import_module(mod_name)
        except (ImportError, ModuleNotFoundError):
            continue
        cls = getattr(mod, "BigVGAN", None)
        if cls is None:
            continue
        raw = cls.__dict__.get("_from_pretrained")
        if raw is None:
            logger.info("[backfill] %s.BigVGAN 未自定义 _from_pretrained，无需补丁", mod_name)
            return True
        fn = raw.__func__ if isinstance(raw, classmethod) else raw
        params = inspect.signature(fn).parameters
        miss = [
            n for n in ("proxies", "resume_download") if n in params and params[n].default is inspect.Parameter.empty
        ]
        if not miss:
            return True  # 已有默认值
        orig = fn

        def _patched(cls_, *args, proxies=None, resume_download=False, **kwargs):  # noqa: ANN001, ANN202
            return orig(cls_, *args, proxies=proxies, resume_download=resume_download, **kwargs)

        _patched.__doc__ = orig.__doc__
        cls._from_pretrained = classmethod(_patched)
        logger.info("[backfill] 已为 %s.BigVGAN._from_pretrained 注入默认值 %s", mod_name, miss)
        return True
    logger.warning("[backfill] 未找到 indextts 内置 bigvgan 模块（候选：%s）", _BIGVGAN_CANDIDATES)
    return False


def _get_global_generation_defaults() -> dict:
    """4.52.1 ``PretrainedConfig._get_global_generation_defaults`` 原样回填。"""
    return dict(_GLOBAL_GENERATION_DEFAULTS)


def _get_non_default_generation_parameters(self) -> dict:
    """4.52.1 ``PretrainedConfig._get_non_default_generation_parameters`` 原样回填。"""
    non_default_generation_parameters = {}
    decoder_attribute_name = None

    # 复合模型没有可实例化的默认 config，退化为用其文本子 config 默认值比较
    try:
        default_config = self.__class__()
    except ValueError:
        decoder_config = self.get_text_config(decoder=True)
        if decoder_config is not self:
            default_config = decoder_config.__class__()
        else:
            default_config = None

    self_decoder_config = self if decoder_attribute_name is None else getattr(self, decoder_attribute_name)

    for parameter_name, default_global_value in self._get_global_generation_defaults().items():
        if hasattr(self_decoder_config, parameter_name):
            is_default_in_config = is_default_generation_value = None
            parameter_value = getattr(self_decoder_config, parameter_name)
            if parameter_value is None:
                continue
            if default_config is not None:
                is_default_in_config = parameter_value == getattr(default_config, parameter_name)
            else:
                is_default_generation_value = parameter_value == default_global_value

            is_non_default = (is_default_in_config is False) or (
                is_default_in_config is None and is_default_generation_value is False
            )
            if is_non_default:
                non_default_generation_parameters[parameter_name] = getattr(self_decoder_config, parameter_name)

    return non_default_generation_parameters


def _patch_pretrained_config_generation_params() -> None:
    from transformers import GenerationConfig, PretrainedConfig

    added = []
    if not hasattr(PretrainedConfig, "_get_global_generation_defaults"):
        PretrainedConfig._get_global_generation_defaults = staticmethod(_get_global_generation_defaults)
        added.append("_get_global_generation_defaults")
    if not hasattr(PretrainedConfig, "_get_non_default_generation_parameters"):
        PretrainedConfig._get_non_default_generation_parameters = _get_non_default_generation_parameters
        added.append("_get_non_default_generation_parameters")
    if not hasattr(PretrainedConfig, "_pre_quantization_dtype"):
        PretrainedConfig._pre_quantization_dtype = None
        added.append("_pre_quantization_dtype")
    # 4.52 的 `return_legacy_cache`（旧 cache 格式回退开关）在 5.x 被移除。
    # vendored generation_utils:2359/2366 读取它；5.x 已无 legacy cache 转换通道，
    # 默认 False 即"不做转换"，与现代 transformers 行为一致。
    if not hasattr(GenerationConfig, "return_legacy_cache"):
        GenerationConfig.return_legacy_cache = False
        added.append("GenerationConfig.return_legacy_cache")
    if added:
        logger.info("[backfill] 配置对象已回填 4.52 生成 API: %s", added)
