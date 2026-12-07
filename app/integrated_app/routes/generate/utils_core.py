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


def _get_generation_cache() -> Any:
    """惰性获取生成结果缓存单例（配置关闭时返回 None）。

    Returns:
        GenerationResultCache 实例（cache_enabled=true）或 None（关闭 / 配置异常）。
    """
    global _GENERATION_CACHE
    if _GENERATION_CACHE is not None:
        return _GENERATION_CACHE
    with _GENERATION_CACHE_LOCK:
        if _GENERATION_CACHE is not None:
            return _GENERATION_CACHE
        try:
            if get_config().pydantic_config.generation.cache_enabled:
                from ...generation_cache import GenerationResultCache

                ttl = float(get_config().pydantic_config.generation.cache_ttl_seconds)
                _GENERATION_CACHE = GenerationResultCache(ttl_seconds=ttl)
                logger.info("[gen-cache] 生成结果缓存已启用 (ttl=%.0fs)", ttl)
            else:
                _GENERATION_CACHE = False  # sentinel：已初始化且为关闭
        except Exception as exc:  # noqa: BLE001
            logger.debug("[gen-cache] 初始化失败，缓存关闭: %s", exc)
            _GENERATION_CACHE = False
    return None if _GENERATION_CACHE is False else _GENERATION_CACHE


def _build_generation_cache_key(
    engine: str,
    text: str,
    voice_or_persona: str,
    tempo_factor: float,
    voice_enhancement: str,
    target_lufs: float,
) -> str:
    """构造生成缓存键（覆盖所有影响最终输出的可见维度）。

    Args:
        engine: 引擎名。
        text: 生成文本。
        voice_or_persona: 音色/角色名（影响克隆结果）。
        tempo_factor: 语速因子。
        voice_enhancement: 增强开关。
        target_lufs: 目标响度。

    Returns:
        确定性缓存键。
    """
    from ...generation_cache import GenerationResultCache

    return GenerationResultCache.make_cache_key(
        engine,
        text,
        voice_or_persona=voice_or_persona,
        tempo_factor=tempo_factor,
        voice_enhancement=str(voice_enhancement),
        target_lufs=target_lufs,
    )


def _idempotency_lookup(key: str, fingerprint: str | None = None) -> str | None:
    """查询幂等缓存，命中且未过期返回缓存文件名（文件仍需存在）。

    Args:
        key: 客户端携带的 Idempotency-Key。
        fingerprint: 本次请求的内容指纹。幂等只对「同一份活的网络重试」成立——
            键相同但内容不同（换文本 / 引擎 / 音色 / 语速）不能把上一次的音频
            当成本次成功结果返回，此时按新请求处理。旧条目（指纹为 None）保持原行为。

    Returns:
        命中则可复用的文件名，否则 None。
    """
    with _IDEMPOTENCY_LOCK:
        entry = _IDEMPOTENCY_CACHE.get(key)
        if not entry:
            return None
        expire_at, filename, stored_fp = entry
        if time.monotonic() >= expire_at:
            _IDEMPOTENCY_CACHE.pop(key, None)
            return None
        if fingerprint and stored_fp and fingerprint != stored_fp:
            logger.warning("[idempotency] 同一 Idempotency-Key 携带不同内容，按新请求处理（不复用上次结果）")
            return None
        path = filename if os.path.isabs(filename) else os.path.join(SAVE_DIR, filename)
        if os.path.isfile(path):
            return filename
        _IDEMPOTENCY_CACHE.pop(key, None)
        return None


def _idempotency_store(key: str, filename: str, fingerprint: str | None = None) -> None:
    """写入幂等缓存（带 TTL 与容量裁剪）。"""
    with _IDEMPOTENCY_LOCK:
        _IDEMPOTENCY_CACHE[key] = (time.monotonic() + _IDEMPOTENCY_TTL_S, filename, fingerprint)
        # 简易容量保护：超过 1024 条时清理过期项
        if len(_IDEMPOTENCY_CACHE) > 1024:
            now = time.monotonic()
            expired = [k for k, val in _IDEMPOTENCY_CACHE.items() if now >= val[0]]
            for k in expired[: len(expired) - 512]:
                _IDEMPOTENCY_CACHE.pop(k, None)


def _gen_max_concurrent() -> int:
    env = os.environ.get("TTS_MAX_CONCURRENT_GENERATIONS")
    if env:
        return max(1, int(env))
    try:
        return max(1, int(get_config().pydantic_config.generation.max_concurrent))
    except Exception:  # noqa: BLE001
        return _MAX_CONCURRENT_GENERATIONS


def _gen_semaphore_timeout() -> float:
    env = os.environ.get("TTS_SEMAPHORE_TIMEOUT_S")
    if env:
        return float(env)
    try:
        return float(get_config().pydantic_config.generation.semaphore_acquire_timeout_s)
    except Exception:  # noqa: BLE001
        # 回退到本模块常量，不能调用自己（那会把一次配置读取失败放大成递归深度耗尽）
        return _SEMAPHORE_ACQUIRE_TIMEOUT_S


def _gen_hard_timeout() -> float:
    env = os.environ.get("TTS_GENERATION_TIMEOUT_S")
    if env:
        return float(env)
    try:
        return float(get_config().pydantic_config.generation.timeout_s)
    except Exception:  # noqa: BLE001
        # 同上：回退常量，不回退到自身
        return _GENERATION_HARD_TIMEOUT_S


def _ensure_content_safe(request: Any, text: str) -> Any:
    """M3：内容安全网关统一入口。返回 HTMLResponse（拦截）或 None（放行）。

    所有 routes/generate/* 与 /v1/audio/speech 均经此单入口，避免散落调用。
    """
    try:
        if not get_config().pydantic_config.security.content_safety_enabled:
            return None
    except Exception as cfg_err:  # noqa: BLE001
        # 配置读取失败 = 本轮根本没做检测。静默放行会让审计与指标里「未检测」与
        # 「检测过且安全」完全同形，故沿用拦截侧同一留痕通道记一条未审计事件。
        # （是否把放行改成拒绝属取向决策，见 Better Harness finding
        # content-safety-gate-fails-open-silently。）
        actor = getattr(request.state, "user", "anonymous") if hasattr(request, "state") else "anonymous"
        from ...security.audit import log_audit

        logger.warning("[content-safety] 开关配置读取失败，本轮未执行内容检测: %s", cfg_err)
        log_audit("content_safety_skipped", actor=str(actor), detail=str(cfg_err)[:200], outcome="not-audited")
        return None
    from ...security.content_safety import get_safety_detector

    result = get_safety_detector().detect(text)
    if not result.is_safe:
        from ...security.audit import log_audit

        actor = getattr(request.state, "user", "anonymous") if hasattr(request, "state") else "anonymous"
        log_audit("content_blocked", actor=str(actor), detail=result.category.value, outcome="blocked")
        # 运维稳定性评估 P1：审核拦截计入 safety 分类（此前 /metrics 完全不可见）。
        # 拦截发生在获取信号量之前，属于请求被拒而非生成失败，故只记分类计数、
        # 不动 success_rate 分母（由 record_generation_error_type 单独承载）。
        try:
            from ...monitor import get_health_monitor

            get_health_monitor().record_generation_error_type("safety")
        except Exception:  # noqa: BLE001
            pass
        return _error_html(request, f"⚠️ 内容安全检测未通过：{result.message}")
    return None


def format_sse_event(
    event_type: str,
    data: dict[str, Any],
    event_id: str | None = None,
    retry: int | None = None,
) -> str:
    """构建 SSE (Server-Sent Events) 格式字符串。

    Why 注释 — retry 默认 3000ms：
        断线重连时 EventSource 默认 3 秒重试；前端若超过 15 秒没收到心跳
        会主动断开。此处显式声明 retry: 3000 让浏览器行为更可预期，
        便于前端统一心跳/重连策略调试。

    Args:
        event_type: 事件类型，如 "progress" / "complete" / "error" / "status" / "engine_switch"。
        data: 事件负载字典，需 JSON Serializable；非基本类型会通过 default=str 兜底。
        event_id: 可选事件 ID，断线重连时作为 Last-Event-ID 回传。
        retry: 可选断线重连间隔（毫秒），默认 3000。

    Returns:
        SSE 协议格式字符串：
            event: {event_type}\\n
            data: {...}\\n
            [id: {event_id}\\n]
            [retry: {retry}\\n]
            \\n
    """
    lines: list[str] = [f"event: {event_type}"]

    # data 序列化：非 JSON Serializable 对象先 default=str 兜底，再失败写 {} 保证流不中断
    try:
        data_str: str = json.dumps(data, ensure_ascii=False)
    except TypeError:
        try:
            data_str = json.dumps(data, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            logger.warning(f"format_sse_event: data 不可 JSON 序列化，已兜底 {{}} | event={event_type}")
            data_str = "{}"
    lines.append(f"data: {data_str}")

    if event_id is not None:
        lines.append(f"id: {event_id}")

    # Why: 显式 retry=3000，见函数级 Why 注释
    lines.append(f"retry: {retry if retry is not None else 3000}")

    return "\n".join(lines) + "\n\n"


def new_task_id() -> str:
    """生成新的任务 ID。

    使用 UUID4（无连字符的 32 位 hex 小写），避免 URL 转义问题，
    同时保证跨进程全局唯一性（不依赖自增 ID / 内存计数器）。

    Returns:
        32 字符小写 hex 字符串，如 "a1b2c3d4e5f6..."
    """
    return uuid.uuid4().hex


async def write_history_and_save_audio(
    audio_bytes: bytes,
    request: dict[str, Any],
    task_id: str,
    persona_id: str | None,
    engine: str,
) -> str:
    """保存生成音频到磁盘，并插入 history_db 历史记录。

    Why 顺序注释 — 先 save_audio 再 insert_history：
        history_db 记录中的 audio_url / filepath 依赖保存后生成的文件名。
        如果先 insert_history 后 save_audio 失败（如磁盘满、PermissionError），
        会产生 history 有记录但音频文件不存在的脏数据。必须先写文件成功，
        再写 DB；保存失败直接抛异常，DB 不会产生悬挂记录。

    Args:
        audio_bytes: 生成的原始音频二进制内容（.wav）。
        request: 请求上下文字典，至少含 "text" 字段用于历史预览。
        task_id: 任务 ID（new_task_id 生成），用作文件名前缀。
        persona_id: 关联音色 ID，无则 None。
        engine: 引擎标识，如 "voxcpm2" / "indextts2"。

    Returns:
        音频访问 URL 字符串，形如 "/api/audio/generated/{task_id}_{ts}.wav"

    Raises:
        PermissionError: 目标目录不可写时抛出，交由全局 error_handler 返回 500。
        OSError: 磁盘满等 IO 错误抛出。
    """
    timestamp: int = int(time.time() * 1000)
    filename: str = f"{task_id}_{timestamp}.wav"
    save_path: str = os.path.join(SAVE_DIR, filename)

    os.makedirs(SAVE_DIR, exist_ok=True)
    async with aiofiles.open(save_path, "wb") as f:
        await f.write(audio_bytes)

    text: str = request.get("text", "") if isinstance(request, dict) else ""
    duration_seconds: float = len(audio_bytes) / (44100 * 2 * 2)  # rough: 44.1kHz/16bit/stereo

    # S-R4: 首次调用时执行一次性 legacy 数据库迁移（幂等）
    # （延迟导入：_migrate_legacy_history_db_if_needed 定义在 utils_engine，
    #  而 engine 依赖 core，顶层导入会成环）
    from .utils_engine import _migrate_legacy_history_db_if_needed

    _migrate_legacy_history_db_if_needed()

    db = get_history_db()
    # P2-7：db.insert 是同步 SQLite 操作，在 async 函数中直接调用会阻塞事件循环。
    # 移至线程池执行（与 _record_to_history_db 的调用方式一致）。
    await asyncio.to_thread(
        db.insert,
        {
            "filename": filename,
            "filepath": save_path,
            "created_at": datetime.now().isoformat(),
            "file_size_bytes": len(audio_bytes),
            "duration_seconds": round(duration_seconds, 2),
            "text_preview": text[:100] if text else "",
            "engine": engine,
            "model_type": request.get("model_type") if isinstance(request, dict) else None,
            "model_size": request.get("model_size") if isinstance(request, dict) else None,
            "persona_name": persona_id,
            "output_format": "wav",
            "is_success": True,
            "error_msg": None,
            "rtf": None,  # gen_start_ts 调用链未透传，RTF 暂置 None（保持既有行为，避免 F821）
        },
    )

    return f"/api/audio/generated/{filename}"


def build_generation_error_response(
    error: TTSError,
    task_id: str,
) -> JSONResponse:
    """构建统一的生成失败 JSON 响应结构。

    Args:
        error: 捕获到的 TTSError 派生异常（含 message / error_code）。
        task_id: 任务 ID，便于前端关联失败任务。

    Returns:
        JSONResponse: HTTP 500 / 4xx（根据异常类型动态取 status）
        {
            "status": "error",
            "task_id": str,
            "error": {
                "code": str,
                "message": str,
                "type": str,
            },
        }
    """
    error_type_name: str = type(error).__name__
    status_code: int = getattr(error, "status_code", 500)
    error_code: str = getattr(error, "error_code", error_type_name)
    message: str = str(error)

    return JSONResponse(
        status_code=status_code,
        content={
            "status": "error",
            "task_id": task_id,
            "error": {
                "code": error_code,
                "message": message,
                "type": error_type_name,
            },
        },
    )


async def _get_generation_semaphore(engine: str) -> asyncio.Semaphore:
    """Return the per-engine semaphore, creating it lazily if needed.

    Args:
        engine: 引擎名称（不区分大小写，默认 voxcpm2）。

    Returns:
        对应引擎的 asyncio.Semaphore 单例。
    """
    engine = (engine or "voxcpm2").lower()
    semaphore: asyncio.Semaphore | None = _generation_semaphores.get(engine)
    if semaphore is None:
        async with _generation_semaphore_lock:
            semaphore = _generation_semaphores.get(engine)
            if semaphore is None:
                semaphore = asyncio.Semaphore(_gen_max_concurrent())
                _generation_semaphores[engine] = semaphore
    return semaphore


def _partial_success_html(filename: str, message: str, degraded_note: str) -> HTMLResponse:
    """渲染"部分成功"HTML 片段（降级重试成功，但质量下降）。

    Args:
        filename: 保存后的音频文件名。
        message: 主成功提示。
        degraded_note: 降级说明（橙字提示）。

    Returns:
        HTMLResponse（200），含内嵌播放器 + audio 标签 + 状态消息。
    """
    safe_filename: str = quote(filename, safe="")
    return HTMLResponse(
        f'<div data-audio-filename="{html.escape(filename)}">'
        f'<audio class="tts-audio-hidden" src="/api/audio/{safe_filename}"></audio>'
        f"{_EMBEDDED_PLAYER_HTML.format(audio_url='/api/audio/' + safe_filename)}"
        f'<div class="status-message success">{html.escape(message)}</div>'
        f'<div class="status-message warning" style="margin-top:8px;color:#f59e0b;">{html.escape(degraded_note)}</div>'
        f"</div>"
    )


def _error_html(
    request: Any,
    error_message: str,
    error_type: str = "general",
    engine_id: str = "",
    title_key: str = "gen_failed",
    status_code: int = 400,
    headers: dict[str, str] | None = None,
) -> HTMLResponse:
    """渲染 HTML 错误片段；优先使用 Jinja2 模板，模板不可用时降级返回安全字符串。

    Args:
        request: FastAPI 请求（用于访问 app.state.templates）。
        error_message: 错误提示文本。
        error_type: 错误分类（general / oom / validation / engine_not_ready）。
        engine_id: 引擎 ID（engine_not_ready 时渲染加载按钮）。
        title_key: 标题的 i18n 键。默认 ``gen_failed``（「生成失败」一类文案）；
            非生成类端点（如音色保存）必须传更贴切的键，否则校验错误会被冠以
            「生成时遇到了一点小状况」这种与操作无关的标题。
        status_code: HTTP 状态码，默认 400。排队超时传 429，硬超时传 503
            （运维稳定性评估 P1：此前 200/400+HTML 让监控统计不到这类失败）。
        headers: 额外响应头（如 ``Retry-After``），与内置 HX-Trigger 合并。

    Returns:
        HTMLResponse（按 status_code），携带 HX-Trigger toast 头及自定义头。
    """
    from ...i18n import get_lang, t

    # 对外错误面：调用方常把 str(exc) 原样传进来，绝对路径会随响应外泄。
    # 在唯一的渲染出口统一脱敏，比要求每个调用方都记得脱敏可靠。
    error_message = redact_paths(error_message, _CLIENT_MESSAGE_MAX_LENGTH)

    lang: str = get_lang(request)
    # 合并自定义头与内置 toast 头（自定义头优先，避免覆盖 HX-Trigger）
    merged_headers: dict[str, str] = {
        "HX-Trigger": json.dumps({"tts-toast": {"type": "error", "message": html.escape(error_message)}}),
    }
    if headers:
        merged_headers.update(headers)
    try:
        templates = request.app.state.templates
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={
                "lang": lang,
                "error_message": error_message,
                "error_type": error_type,
                "engine_id": engine_id,
                "title_key": title_key,
            },
            status_code=status_code,
            headers=merged_headers,
        )
    except Exception:  # noqa: BLE001
        # 降级不再静默：模板路径失败会让 toast 消失，必须留下可查证据
        logger.exception("[_error_html] 错误模板渲染失败，降级为内联片段（toast 提示将丢失）")
        # 极端降级：仍保证 HTML 转义，防 XSS
        # 标题与按钮文案走 i18n，不再写死中文「生成失败」/「加载模型」——
        # 写死会让非生成类端点（音色保存等）的校验错误被冠以「生成失败」，
        # 且英文/日文界面上冒出中文。t() 自身有兜底，正常不会抛。
        try:
            title: str = html.escape(t(title_key, lang))
            load_label: str = html.escape(t("load_now", lang))
        except Exception:  # noqa: BLE001 - 降级路径的最后防线
            title = html.escape(title_key)
            load_label = "Load"
        load_btn: str = ""
        if error_type == "engine_not_ready" and engine_id:
            load_btn = (
                f'<button type="button" onclick="window.switchModel(\'{html.escape(engine_id)}\')" '
                f'style="margin-top:8px;padding:4px 12px;border-radius:4px;background:var(--p500);'
                f'color:#fff;border:none;cursor:pointer;font-size:12px">{load_label}</button>'
            )
        return HTMLResponse(
            f'<div class="tts-error-block" data-error-type="{html.escape(error_type)}">'
            f'<div class="error-title">{title}</div>'
            f'<div class="error-message">{html.escape(error_message)}</div>'
            f"{load_btn}"
            f"</div>",
            status_code=status_code,
            headers=merged_headers,
        )


def _success_html(filename: str, status_message: str) -> HTMLResponse:
    """渲染成功 HTML 片段（audio + 成功状态）。

    Args:
        filename: 音频文件名。
        status_message: 成功提示文本。

    Returns:
        HTMLResponse（200）。
    """
    safe_filename: str = quote(filename, safe="")
    return HTMLResponse(
        f'<div data-audio-filename="{html.escape(filename)}">'
        f'<audio class="tts-audio-hidden" src="/api/audio/{safe_filename}"></audio>'
        f"{_EMBEDDED_PLAYER_HTML.format(audio_url='/api/audio/' + safe_filename)}"
        f'<div class="status-message success">{html.escape(status_message)}</div>'
        f"</div>"
    )
