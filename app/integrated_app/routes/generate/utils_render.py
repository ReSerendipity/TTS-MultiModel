# SPDX-FileCopyrightText: Copyright (c) 2024-2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS-03：``routes/generate/utils`` 拆分模块。"""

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
from .utils_core import (  # noqa: F401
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
from .utils_engine import (  # noqa: F401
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


def _safe_error_msg(exc: BaseException) -> str:
    """根据异常类型与消息内容返回用户友好的错误消息（U9 技术术语脱敏）。

    Args:
        exc: 已捕获的异常对象。

    Returns:
        用户可读的错误描述（中文，不含文件路径/堆栈等技术细节）。
    """
    if isinstance(exc, InsufficientVRAMError):
        return f"显存不足：{redact_paths(str(exc))}"
    if isinstance(exc, EngineSwitchError):
        return f"引擎切换失败：{redact_paths(str(exc))}"
    if isinstance(exc, TTSError):
        return redact_paths(str(exc))

    exc_str: str = str(exc)
    lowered: str = exc_str.lower()

    # U9: 通用子串映射 — 不依赖异常类型，先把技术术语翻译成可操作提示。
    for pattern, friendly in _FRIENDLY_ERROR_PATTERNS:
        if pattern in lowered:
            return friendly

    if isinstance(exc, RuntimeError):
        if "cuda" in lowered or "vram" in lowered or "out of memory" in lowered:
            return "显存不足，请尝试缩短文本、关闭其他GPU程序，或在设置中切换到CPU模式"
        return f"运行时错误：{redact_paths(exc_str)}"
    if isinstance(exc, ValueError):
        return f"参数错误：{redact_paths(exc_str)}"
    if isinstance(exc, FileNotFoundError):
        return "参考音频文件不存在或已被删除，请重新上传"
    if isinstance(exc, TimeoutError):
        return "请求超时，请稍后重试"
    if isinstance(exc, ConnectionError):
        return "网络连接异常，请检查网络"
    return "生成失败，请稍后重试"


def _log_generation(
    endpoint_name: str,
    text: str,
    engine: str,
    voice_or_persona: str,
    success: bool,
    duration: float,
    is_degraded: bool = False,
    error_msg: str | None = None,
) -> None:
    """记录生成操作日志（写入 health_monitor + operation_log）。

    Args:
        endpoint_name: 路由端点标识（如 clone/design/script）。
        text: 生成文本。
        engine: 引擎名称。
        voice_or_persona: 音色/角色名称。
        success: 是否成功。
        duration: 总耗时（秒）。
        is_degraded: 是否降级后成功（OOM 重试）。
        error_msg: 失败错误信息（仅 success=False）。
    """
    if success:
        increment_generation(success=True)
        details: dict[str, Any] = {
            "endpoint": endpoint_name,
            "engine": engine,
            "voice_persona": voice_or_persona,
            "text_length": len(text),
            "duration": round(duration, 2),
        }
        if is_degraded:
            details["degraded"] = True
        log_operation("generation", f"{endpoint_name} success ({duration:.1f}s)", details)
        log_audit("generation", detail=f"endpoint={endpoint_name} engine={engine}", outcome="success")
    else:
        increment_generation(success=False)
        details = {
            "endpoint": endpoint_name,
            "engine": engine,
            "voice_persona": voice_or_persona,
            "text_length": len(text),
            "duration": round(duration, 2),
        }
        if error_msg:
            details["error"] = str(error_msg)
        log_operation("generation", f"{endpoint_name} failed ({duration:.1f}s)", details)
        log_audit("generation", detail=f"endpoint={endpoint_name} engine={engine}", outcome="failure")


def _record_generation_failure(error_type: str, duration: float | None = None) -> None:
    """把一次生成失败写入 HealthMonitor 的分类计数与成功率分母（运维稳定性评估 P1）。

    Why 独立辅助 + 为什么这里必须调 record_generation(False)：
        盘点发现失败路径此前**从未**调用 ``monitor.record_generation(success=False)``
        （只有 5 处 success=True 调用），导致 HealthMonitor 的 errors/success_rate
        恒为满分、SLO 侧看不到任何失败。本函数是失败进入监控器的唯一入口。

    本函数绝不抛异常——监控埋点失败不能影响错误响应。

    Args:
        error_type: timeout / oom / param / safety / other。
        duration: 可选耗时（秒），提供时同步入延迟直方图。
    """
    try:
        from ...monitor import get_health_monitor

        mon = get_health_monitor()
        mon.record_generation(success=False)
        mon.record_generation_error_type(error_type)
        if duration is not None:
            mon.record_latency(duration)
    except Exception as fe:  # noqa: BLE001
        logger.debug("[metrics] 失败分类记录跳过: %s", fe)


def _apply_post_processing_to_file(
    filename: str,
    tempo_factor: float,
    voice_enhancement: str | bool,
    target_lufs: float,
) -> str:
    """对已保存的音频文件应用后处理，输出为 *_pp.wav。

    Args:
        filename: 原始文件名（相对 SAVE_DIR，或绝对路径）。
        tempo_factor: 语速因子（1.0 不变，>1 更快，<1 更慢）。
        voice_enhancement: 是否启用语音增强（str "true"/"false" 或 bool）。
        target_lufs: 响度归一化目标 LUFS（默认 -16.0）。

    Returns:
        处理后的新文件名；无需处理则返回原文件名。
    """
    if tempo_factor == 1.0 and not voice_enhancement and target_lufs == -16.0:
        return filename

    from scipy.io import wavfile

    # 延迟导入：_parse_bool_form 定义在 utils_exec，而 exec 依赖 render，顶层导入会成环
    from .utils_exec import _parse_bool_form

    audio_path: str = filename if os.path.isabs(filename) else os.path.join(SAVE_DIR, filename)
    if not os.path.isfile(audio_path):
        logger.warning(f"后处理: 音频文件未找到: {audio_path}")
        return filename

    try:
        sr, data = wavfile.read(audio_path)
        if data.dtype == np.int16:
            audio: np.ndarray = data.astype(np.float32) / 32768.0
        elif data.dtype == np.int32:
            audio = data.astype(np.float32) / 2147483648.0
        elif data.dtype == np.float32:
            audio = data.copy()
        else:
            audio = data.astype(np.float32)

        if audio.ndim > 1:
            audio = audio.mean(axis=1)

        processed: np.ndarray = enhance_audio(
            audio,
            sr,
            normalize=True,
            tempo_factor=tempo_factor,
            voice_enhancement=voice_enhancement
            if isinstance(voice_enhancement, bool)
            else _parse_bool_form(voice_enhancement),
            target_lufs=target_lufs,
        )

        base, ext = os.path.splitext(filename)
        new_filename: str = f"{base}_pp{ext}"
        new_path: str = new_filename if os.path.isabs(new_filename) else os.path.join(SAVE_DIR, new_filename)

        # P2 安全修复（对齐 _save_wav_compatible）：后处理输出 *_pp.wav 同样嵌入
        # FFT 扩频水印（16-20kHz，source_id=WATERMARK_SOURCE_ID），确保经后处理
        # 导出的音频仍可溯源。水印失败仅记录 warning，不阻塞后处理（与主路径一致）。
        # 包装通用熔断器（BACKEND_DESIGN_ASSESSMENT §反模式 #6）：水印是「可选依赖」，
        # 其持续失败（如底层算子异常）会触发熔断，快速跳过水印而非反复重试拖慢主路径。
        # 开关 security.audio_watermark_enabled（默认 True，NEXT 评估 P2-2）。
        try:
            from ...circuit_breaker import CircuitBreakerOpenError, get_circuit_breaker
            from ...watermark import WATERMARK_SOURCE_ID, WatermarkEmbedError, watermark_audio, watermark_enabled

            _cb = get_circuit_breaker("watermark_svc")

            def _embed(audio: np.ndarray) -> tuple:
                return watermark_audio(
                    audio.astype(np.float32),
                    sr,
                    enable=watermark_enabled(),
                    source_id=WATERMARK_SOURCE_ID,
                    output_path=new_path,
                )

            processed, wm_meta = _cb.call(_embed, processed)
            # 低采样率输入会被上采样后再嵌水印，写盘必须跟随新采样率
            sr = int(wm_meta.get("sample_rate_out") or sr)
            if wm_meta.get("watermarked"):
                logger.debug(
                    "后处理水印嵌入成功: source=%s, snr=%.1fdB, hash=%s",
                    wm_meta.get("source_id", ""),
                    wm_meta.get("snr_db", 0.0),
                    wm_meta.get("content_hash", ""),
                )
            else:
                logger.warning("后处理水印嵌入失败（已写 .provenance.json 侧车），*_pp.wav 无来源标识: %s", new_path)
        except WatermarkEmbedError:
            # block 档：未嵌入可溯源水印的后处理产出不允许写出 → 上抛（由外层兜底中止后处理）
            raise
        except CircuitBreakerOpenError as cboe:
            logger.warning("[后处理水印] 熔断器已打开，跳过水印嵌入（音频正常写出）: %s", cboe)
        except Exception as wm_exc:  # noqa: BLE001
            logger.debug("后处理水印嵌入异常（已忽略，音频正常写入）: %s", wm_exc)

        output: np.ndarray = (processed * 32768.0).clip(-32768, 32767).astype(np.int16)
        wavfile.write(new_path, sr, output)

        logger.info(f"后处理已应用: {filename} -> {new_filename}")
        return new_filename
    except Exception as e:  # noqa: BLE001
        logger.error(f"后处理失败 {filename}: {e}")
        return filename


def validate_reference_audio_quality(
    filepath: str,
    min_seconds: float = 3.0,
    silence_rms_threshold: float = 0.001,
    max_seconds: float = 30.0,
    fail_open_on_decode_error: bool = True,
) -> str | None:
    """P0 安全整改：校验参考音频时长与语音活动。

    使用 soundfile 解码后计算时长与 RMS 能量，拒绝过短、超长或近静音文件。
    默认保留解码失败 fail-open 的兼容行为；上传入口必须显式 fail-closed。

    Args:
        filepath: 已保存的音频文件绝对路径。
        min_seconds: 最小时长（秒），0 表示关闭下限校验。
        silence_rms_threshold: RMS 能量低于此值视为近静音。
        max_seconds: 最大时长（秒），0 表示关闭上限校验。
        fail_open_on_decode_error: True 时解码失败放行；False 时返回明确错误。

    Returns:
        None 表示通过；字符串为失败原因（供错误响应使用）。
    """
    if min_seconds <= 0 and max_seconds <= 0:
        return None
    try:
        import numpy as np
        import soundfile as sf

        data, sr = sf.read(filepath, always_2d=True)
        duration = len(data) / float(sr)
        if min_seconds > 0 and duration < min_seconds:
            return f"参考音频时长过短（{duration:.1f}s < {min_seconds:g}s），请上传至少 {min_seconds:g}s 的清晰语音"
        if max_seconds > 0 and duration > max_seconds:
            return f"参考音频时长超长（{duration:.1f}s > {max_seconds:g}s），请上传不超过 {max_seconds:g}s 的清晰语音"
        mono = data.mean(axis=1)
        rms = float(np.sqrt(np.mean(mono.astype(np.float64) ** 2)))
        if rms < silence_rms_threshold:
            return "参考音频几乎为静音，请上传包含清晰人声的音频片段"
        return None
    except Exception:  # noqa: BLE001
        logger.debug("参考音频质量校验跳过（解码失败）: %s", filepath)
        if fail_open_on_decode_error:
            return None
        return "参考音频无法解码或校验失败，请重新上传有效音频"


def _get_reference_audio_duration_limits() -> tuple[float, float]:
    """读取上传参考音频的共享时长上下限；配置异常时回退到安全默认值。"""
    try:
        security = get_config().pydantic_config.security
        return float(security.reference_audio_min_seconds), float(security.reference_audio_max_seconds)
    except Exception:  # noqa: BLE001
        return 3.0, 30.0


def resolve_reference_audio_path(value: str | None) -> str | None:
    """将客户端传入的 ``ref_audio_path`` 字段解析为服务端参考音频路径。

    该字段现在只接受 ``/api/upload/audio`` 返回的 ``upload_id``，不再接受
    任意本地路径。空值表示未指定；非法、不存在或匹配不唯一的 ID 均拒绝。

    Args:
        value: 客户端提交的 upload_id；None 或空字符串表示未指定。

    Returns:
        uploads 目录内唯一匹配文件的绝对路径；未指定时返回 None。

    Raises:
        ValueError: 输入不是合法 upload_id，或 ID 无法唯一解析到目录内文件。
    """
    if value is None or value == "":
        return None
    if not is_upload_id(value):
        raise ValueError("参考音频格式无效：ref_audio_path 必须传入 /api/upload/audio 返回的 upload_id")
    resolved = resolve_uploaded_audio_id(value)
    if resolved is None:
        raise ValueError("参考音频 upload_id 无效、文件不存在或匹配不唯一，请重新上传")
    return resolved


async def save_uploaded_audio(
    request: Any,
    upload_file: UploadFile | None,
    upload_dir: str | None = None,
    max_size_mb: int = 25,
    title_key: str = "gen_failed",
) -> tuple[str | None, HTMLResponse | None]:
    """保存上传的音频文件，返回 (path, None) 或 (None, error_html)。

    Args:
        request: FastAPI 请求（用于渲染错误 HTML）。
        upload_file: FastAPI UploadFile（可为 None）。
        upload_dir: 保存目录；默认 {SAVE_DIR}/uploads。
        max_size_mb: 最大文件大小 MB（仅用于错误消息显示；硬限制仍以 MAX_UPLOAD_SIZE_BYTES 为准）。
        title_key: 校验失败片段的标题 i18n 键。非生成类调用方（如音色保存）
            应传 ``op_failed``，否则上传校验错误会显示成「生成失败」。

    Returns:
        成功: (绝对保存路径, None)
        失败: (None, HTMLResponse 400 / 413)，参考音频超长时返回 413。

    Raises:
        OSError: 文件写入失败。
    """
    if not upload_file or not upload_file.filename:
        return None, None

    if upload_dir is None:
        upload_dir = os.path.join(SAVE_DIR, "uploads")
    os.makedirs(upload_dir, exist_ok=True)

    safe_name: str = os.path.basename(upload_file.filename)
    _, ext = os.path.splitext(safe_name)
    if ext.lower() not in ALLOWED_AUDIO_EXTENSIONS:
        return None, _error_html(request, f"不支持的音频格式: {ext}", title_key=title_key)

    upload_path: str = os.path.join(upload_dir, f"{int(time.time())}_{safe_name}")
    content: bytes = await upload_file.read()
    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        return None, _error_html(
            request,
            f"上传文件大小超过 {MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)}MB 限制",
            title_key=title_key,
        )

    # P0 安全修复：写盘前执行魔术字节校验（fail-closed 白名单模式）
    from ..audio import _validate_audio_content

    ext_lower = ext.lower()
    if not _validate_audio_content(content[:16], ext_lower):
        return None, _error_html(
            request,
            f"音频文件内容与声明格式不匹配（{ext_lower}），可能为伪装文件",
            title_key=title_key,
        )

    async with aiofiles.open(upload_path, "wb") as f:
        await f.write(content)

    # P0 安全整改：参考音频时长 + 语音活动门槛（拒绝过短/超长/近静音文件）。
    # 与独立 /api/upload/audio 共用同一配置读取和质量校验函数。
    min_sec, max_sec = _get_reference_audio_duration_limits()
    quality_err = validate_reference_audio_quality(
        upload_path,
        min_seconds=min_sec,
        max_seconds=max_sec,
        fail_open_on_decode_error=False,
    )
    if quality_err:
        with contextlib.suppress(OSError):
            os.remove(upload_path)
        status_code = 413 if quality_err.startswith("参考音频时长超长") else 400
        return None, _error_html(request, quality_err, title_key=title_key, status_code=status_code)

    return upload_path, None


async def resolve_persona_ref(
    request: Any,
    persona_name: str | None,
) -> tuple[str | None, HTMLResponse | None]:
    """将 Persona 名称解析为参考音频路径。

    Args:
        request: FastAPI 请求（用于渲染错误 HTML）。
        persona_name: Persona 音色名称（必须是裸文件名，不含目录成分）。

    Returns:
        成功: (wav_path, None)
        失败/不存在: (None, HTMLResponse 400)
    """
    if not persona_name:
        return None, None

    from ...persona_manager import PERSONA_DIR, load_persona_embedding

    # 音色名必须是单段裸名：此前只靠 os.path.basename 削掉分隔符，既挡不住
    # 同目录内的命名混淆，也让非法输入被静默改写成另一个名字去查。
    if not is_bare_filename(persona_name):
        return None, _error_html(request, f"音色名格式不合法: {persona_name}")

    safe_name: str = persona_name
    persona_data: Any | None = load_persona_embedding(safe_name)
    if persona_data is None:
        return None, _error_html(request, f"音色不存在: {safe_name}")

    # 处理不同返回格式（兼容 .pt 缓存嵌入和在线计算）
    # 情况 1: 在线计算分支 -> 返回二元组 (wav_path, ref_text)
    # 情况 2: .pt 缓存分支 -> 直接返回嵌入对象（此时音频文件必然存在）
    # 情况 3: 其它对象 -> 按音色名回到 PERSONA_DIR 内定位
    wav_path: str | None = None
    if isinstance(persona_data, tuple) and len(persona_data) == 2:
        wav_path = str(persona_data[0])
    elif isinstance(persona_data, (str, os.PathLike)):
        wav_path = str(persona_data)
    else:
        wav_path = os.path.join(PERSONA_DIR, f"{safe_name}.wav")

    # 返回值来自引擎侧，不假定它仍在 PERSONA_DIR 内：用同一把包含性尺子再过一次。
    contained = ensure_within_dir(PERSONA_DIR, wav_path or "")
    if contained and os.path.isfile(contained):
        return contained, None
    return None, _error_html(request, f"音色文件不存在: {safe_name}")


def pre_validate(
    request: Any,
    engine_name: str | None,
    text: str | None,
    max_length: int | None = None,
) -> HTMLResponse | None:
    """生成前预校验：引擎就绪 + 文本非空 + 长度限制。

    Args:
        request: FastAPI 请求。
        engine_name: 引擎名（None 用当前引擎）。
        text: 生成文本。
        max_length: 最大字符数；**None 时按引擎推导**（见
            ``config.get_engine_text_limit``），不再回退成"不限制"。
            WHY：旧行为下"不传/传全局值"会让后端允许比 UI 计数器更长的文本，
            用户看到计数标红却能提交，API 客户端更可塞进近万字符让模型超范围产出。

    Returns:
        校验失败返回 HTMLResponse，成功返回 None。
    """
    model_not_ready: HTMLResponse | None = _check_engine_ready(request, engine_name)
    if model_not_ready:
        return model_not_ready
    if not text or not text.strip():
        return _error_html(request, "文本不能为空")
    if max_length is None:
        from ...config import get_engine_text_limit
        from ...model_registry import registry

        # engine_name 为空表示"用当前引擎"（与 _check_engine_ready 同口径），
        # 这里必须同样回退，否则会错取 voxcpm2 档上限。
        max_length = get_engine_text_limit(engine_name or registry.current_engine)
    if max_length and len(text) > max_length:
        return _error_html(request, f"文本长度超过限制（最大 {max_length} 字符）")
    return None
