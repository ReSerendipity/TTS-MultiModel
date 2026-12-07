# SPDX-FileCopyrightText: Copyright (c) 2024-2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS-03：``routes/generate/utils.py`` 门面。

原 2,236 行模块拆为：

- ``utils_common``：导入、常量、模板
- ``utils_core``：缓存/幂等/并发闸门/SSE/历史落库
- ``utils_engine``：引擎就绪、Edge-TTS 回退、旧库迁移
- ``utils_render``：错误页/日志/后处理/参考音频/预校验
- ``utils_exec``：OOM 重试、生成执行、上传与文本校验

公共导入路径保持不变。
"""

from __future__ import annotations

from .utils_common import *  # noqa: F401,F403
from .utils_common import (  # noqa: F401
    _CLIENT_MESSAGE_MAX_LENGTH,
    _DIALECT_NAMES,
    _EMBEDDED_PLAYER_HTML,
    _FRIENDLY_ERROR_PATTERNS,
    _GENERATION_CACHE,
    _GENERATION_CACHE_LOCK,
    _GENERATION_HARD_TIMEOUT_S,
    _IDEMPOTENCY_CACHE,
    _IDEMPOTENCY_LOCK,
    _IDEMPOTENCY_TTL_S,
    _LEGACY_HISTORY_DB_PATH,
    _MAX_CONCURRENT_GENERATIONS,
    _SEMAPHORE_ACQUIRE_TIMEOUT_S,
    _generation_retry_counter,
    _generation_semaphore_lock,
    _generation_semaphores,
    _last_oom_auto_reload_ts,
    _legacy_history_migrated,
    _legacy_migration_lock,
    _time_estimator,
)
from .utils_core import (
    _build_generation_cache_key,
    _ensure_content_safe,
    _error_html,
    _gen_hard_timeout,
    _gen_max_concurrent,
    _gen_semaphore_timeout,
    _get_generation_cache,
    _get_generation_semaphore,
    _idempotency_lookup,
    _idempotency_store,
    _partial_success_html,
    _success_html,
    build_generation_error_response,
    format_sse_event,
    new_task_id,
    write_history_and_save_audio,
)
from .utils_engine import (
    EdgeTTSFallbackUnavailableError,
    _check_engine_ready,
    _engine_model_files_present,
    _is_weightless_engine,
    _main_engine_unavailable,
    _maybe_edge_tts_fallback,
    _migrate_legacy_history_db_if_needed,
    _record_to_history_db,
    _suppress_os_errors,
    _synthesize_edge_tts_wav,
)
from .utils_exec import (
    _bind_request_id,
    _execute_generation,
    _execute_generation_impl,
    _merge_dialect,
    _parse_bool_form,
    _run_with_oom_retry,
    _schedule_oom_auto_recovery,
    _store_generation_result,
    load_reference_audio,
    validate_audio_upload,
    validate_text_input,
)
from .utils_render import (
    _apply_post_processing_to_file,
    _get_reference_audio_duration_limits,
    _log_generation,
    _record_generation_failure,
    _safe_error_msg,
    pre_validate,
    resolve_persona_ref,
    resolve_reference_audio_path,
    save_uploaded_audio,
    validate_reference_audio_quality,
)

__all__ = [
    "EdgeTTSFallbackUnavailableError",
    "_apply_post_processing_to_file",
    "_bind_request_id",
    "_build_generation_cache_key",
    "_check_engine_ready",
    "_engine_model_files_present",
    "_ensure_content_safe",
    "_error_html",
    "_execute_generation",
    "_execute_generation_impl",
    "_gen_hard_timeout",
    "_gen_max_concurrent",
    "_gen_semaphore_timeout",
    "_get_generation_cache",
    "_get_generation_semaphore",
    "_get_reference_audio_duration_limits",
    "_idempotency_lookup",
    "_idempotency_store",
    "_is_weightless_engine",
    "_log_generation",
    "_main_engine_unavailable",
    "_maybe_edge_tts_fallback",
    "_merge_dialect",
    "_migrate_legacy_history_db_if_needed",
    "_parse_bool_form",
    "_partial_success_html",
    "_record_generation_failure",
    "_record_to_history_db",
    "_run_with_oom_retry",
    "_safe_error_msg",
    "_schedule_oom_auto_recovery",
    "_store_generation_result",
    "_success_html",
    "_suppress_os_errors",
    "_synthesize_edge_tts_wav",
    "build_generation_error_response",
    "format_sse_event",
    "load_reference_audio",
    "new_task_id",
    "pre_validate",
    "resolve_persona_ref",
    "resolve_reference_audio_path",
    "save_uploaded_audio",
    "validate_audio_upload",
    "validate_reference_audio_quality",
    "validate_text_input",
    "write_history_and_save_audio",
]


import sys as _sys
import types as _types

from . import utils_common as _utils_common
from . import utils_core as _utils_core
from . import utils_engine as _utils_engine
from . import utils_exec as _utils_exec
from . import utils_render as _utils_render

_IMPLEMENTATIONS = (_utils_common, _utils_core, _utils_engine, _utils_render, _utils_exec)


class _GenerateUtilsModule(_types.ModuleType):
    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        for module in _IMPLEMENTATIONS:
            if name in module.__dict__:
                setattr(module, name, value)


_sys.modules[__name__].__class__ = _GenerateUtilsModule
