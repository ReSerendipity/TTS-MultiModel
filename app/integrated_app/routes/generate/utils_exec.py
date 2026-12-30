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
from .utils_core import *  # noqa: F401,F403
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
from .utils_engine import *  # noqa: F401,F403
from .utils_engine import (  # noqa: F401
    _check_engine_ready,
    _migrate_legacy_history_db_if_needed,
    _record_to_history_db,
    _suppress_os_errors,
)
from .utils_render import *  # noqa: F401,F403
from .utils_render import (  # noqa: F401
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


def _run_with_oom_retry(
    run_fn: Any,
    endpoint_name: str,
    degraded_fn: Any | None = None,
    max_retries: int = 2,
) -> tuple[Any, str, str | None]:
    """执行生成函数；OOM 时自动清理显存并使用降级参数重试。

    WHY 返回类型必须写成三元组：本函数**所有** return 点都是
    ``return result, msg, degraded_note``，但签名长期写成 ``tuple[Any, str]``，
    靠两处 ``# type: ignore[return-value]`` 压制。结果是 mypy 反过来把
    **正确的**三元解包调用点报成 ``Need more than 2 values to unpack``
    （clone.py 与 utils._execute_generation 各一处），把一个类型标注的谎
    变成了 34 条 misc 噪音里最像真 bug 的信号。标注必须与实现一致。

    Args:
        run_fn: 原始生成可调用，返回 (result, msg)。
        endpoint_name: 端点名称（用于日志）。
        degraded_fn: 降级生成可调用（相同签名）；None 则复用 run_fn。
        max_retries: 最大降级重试次数。

    Returns:
        (result, msg[, degraded_note]) 三元组（degraded_note 为 None 表示未降级）

    Raises:
        RuntimeError: 多次重试仍 OOM 时抛出友好中文错误。
        其他异常：非 OOM 异常原样抛出。
    """
    _generation_retry_counter["total"] += 1
    degraded_note: str | None = None
    retry_count: int = 0

    try:
        result, msg = run_fn()
        return result, msg, degraded_note
    except Exception as e:  # noqa: BLE001
        if not is_oom_error(e):
            # 用户主动取消是正常操作，不能进错误面（本项目有基于 ERROR 的告警链路）
            _log = logger.info if isinstance(e, GenerationCancelledError) else logger.error
            _log(f"{endpoint_name} failed (non-OOM): {e}")
            raise

        logger.warning(f"{endpoint_name} hit OOM, attempting degraded retry...")
        _generation_retry_counter["oom_retries"] += 1
        free_gpu_memory()

        while retry_count < max_retries:
            retry_count += 1
            # 指数退避 + 抖动（BACKEND_DESIGN_ASSESSMENT §反模式 #6 中期项）：
            # 连续 OOM 往往是显存尚未完全释放，立即重试成功率低且加剧抖动；
            # 退避给 GPU 显存回收留出时间。base=1s，caps 在 8s，叠加 ±20% 抖动。
            backoff = min(1.0 * (2 ** (retry_count - 1)), 8.0)
            jitter = backoff * 0.2 * random.uniform(-1.0, 1.0)
            sleep_s = max(0.0, backoff + jitter)
            logger.info("%s OOM 重试前退避 %.1fs（第 %d/%d 次）", endpoint_name, sleep_s, retry_count, max_retries)
            time.sleep(sleep_s)
            try:
                degraded_note = "由于显存限制，已自动降低生成质量参数以完成生成。"
                if degraded_fn:
                    result, msg = degraded_fn()
                else:
                    result, msg = run_fn()
                return result, msg, degraded_note
            except Exception as retry_e:  # noqa: BLE001
                if not is_oom_error(retry_e):
                    raise
                logger.warning(f"{endpoint_name} OOM retry {retry_count}/{max_retries} failed")
                free_gpu_memory()

        # 运维稳定性评估 P1-4：抛专用异常子类而非裸 RuntimeError。
        # Why：耗尽文案是中文，不含 is_oom_error() 英文模式，此前监控分类会被
        # 误判为 other。专用类型让 oom 分类与自愈触发都可靠；继承 RuntimeError
        # 保持既有 except RuntimeError 调用方兼容。
        raise OOMRetryExhaustedError(
            "显存不足，已尝试降级重试但仍失败。请尝试缩短文本、关闭其他GPU程序，或在设置中切换到CPU模式"
        ) from None


def _schedule_oom_auto_recovery(endpoint_name: str) -> None:
    """OOM（含重试耗尽）后调度一次后台自动重载：卸载当前引擎 → 重新加载。

    设计约束（对齐评估报告 P1-4「自动重载，失败则交由容器重启」）：
    - 默认开启（``generation.oom_auto_reload``），设 false 退回旧的「只靠容器重启」。
    - 冷却窗口（``oom_auto_reload_cooldown_s``）：窗口内不重复触发，防止权重损坏时
      反复重载风暴把 GPU 拖死。
    - 获取 per-engine 信号量（最多 120s）串行化：重载不与正在跑的推理抢显存；
      拿不到槽位就放弃本次（下次 OOM 再试）。
    - 重载后轮询 ``registry.is_engine_ready()``（上限 600s）判成败：成功发 INFO 告警、
      失败发 CRITICAL 告警并标 error——此时 ``/readyz`` 仍 503，容器编排据此重启兜底。
    - 本函数绝不抛异常：恢复调度失败不能影响正在返回给用户的 OOM 错误响应。

    Args:
        endpoint_name: 触发 OOM 的端点名（诊断用）。
    """
    global _last_oom_auto_reload_ts
    try:
        cfg = get_config().pydantic_config.generation
        if not getattr(cfg, "oom_auto_reload", True):
            return
        cooldown = float(getattr(cfg, "oom_auto_reload_cooldown_s", 300.0))
    except Exception:  # noqa: BLE001
        cooldown = 300.0
    now = time.time()
    if now - _last_oom_auto_reload_ts < cooldown:
        logger.warning(
            "[oom-recovery] %s 距上次自动重载仅 %.0fs（冷却 %.0fs），跳过本次",
            endpoint_name,
            now - _last_oom_auto_reload_ts,
            cooldown,
        )
        return
    _last_oom_auto_reload_ts = now

    async def _recover() -> None:
        from ...model_registry import registry
        from ...monitor import get_health_monitor
        from ...observability.alerting import Alert, AlertSeverity, get_alert_manager

        loop = asyncio.get_running_loop()
        sem: asyncio.Semaphore | None = None
        acquired = False
        engine: str = registry.current_engine or "voxcpm2"
        try:
            sem = await _get_generation_semaphore(engine)
            try:
                await asyncio.wait_for(sem.acquire(), timeout=120.0)
                acquired = True
            except asyncio.TimeoutError:
                logger.warning("[oom-recovery] 120s 内未获取到生成槽位，放弃本次自动重载（等待下次 OOM）")
                return

            logger.warning("[oom-recovery] 开始受控重载引擎 %s（卸载→重新加载）", engine)
            get_health_monitor().set_model_status("unloading")

            def _reload_worker() -> None:
                # 同步链路线程内执行：重新加载当前引擎。load_* 生成器内部已含
                # "卸载旧引擎 + GC + empty_cache" 阶段（见 model_manager_core.load
                # 的 phase=init），无需再单独 unload；且必须完整消费才会真正加载
                # （与 routes/model.py._run_load 同样的 4 元组消费方式）。
                from ...model_manager import (
                    load_indextts2,
                    load_indextts20,
                    load_voxcpm2,
                    switch_engine,
                )

                if engine == "indextts2":
                    _gen = load_indextts2()
                elif engine == "indextts20":
                    _gen = load_indextts20()
                elif engine == "voxcpm2":
                    _gen = load_voxcpm2()
                else:
                    _gen = switch_engine(engine)
                for _evt in _gen:
                    _status = _evt[0] if isinstance(_evt, tuple) and _evt else str(_evt)
                    logger.debug("[oom-recovery] 重载进度: %s", _status)

            try:
                await loop.run_in_executor(None, _reload_worker)
            except Exception as re_exc:  # noqa: BLE001
                get_health_monitor().set_model_status("error")
                get_alert_manager().emit(
                    Alert(
                        severity=AlertSeverity.CRITICAL,
                        title=f"OOM 后自动重载失败：{re_exc}",
                        detail=f"引擎={engine} 场景={endpoint_name}；服务保持未就绪（/readyz=503），交由容器重启兜底",
                        source="oom_auto_recovery",
                    )
                )
                return

            deadline = loop.time() + 600.0
            while loop.time() < deadline:
                if registry.is_engine_ready():
                    break
                await asyncio.sleep(2.0)
            if registry.is_engine_ready():
                get_health_monitor().set_model_status("ready")
                get_health_monitor().record_oom_auto_recovery()
                get_alert_manager().emit(
                    Alert(
                        severity=AlertSeverity.INFO,
                        title="OOM 后引擎已自动重载恢复",
                        detail=f"引擎={engine}，服务重新就绪（/readyz=200）",
                        source="oom_auto_recovery",
                    )
                )
                logger.info("[oom-recovery] 引擎 %s 自动重载完成，服务恢复就绪", engine)
            else:
                get_health_monitor().set_model_status("error")
                get_alert_manager().emit(
                    Alert(
                        severity=AlertSeverity.CRITICAL,
                        title="OOM 后自动重载超时未就绪",
                        detail=f"引擎={engine}；服务保持未就绪（/readyz=503），交由容器重启兜底",
                        source="oom_auto_recovery",
                    )
                )
                logger.error("[oom-recovery] 引擎 %s 重载后 600s 内未就绪", engine)
        except Exception as outer:  # noqa: BLE001
            logger.error("[oom-recovery] 自动重载流程异常（已忽略，交由后续请求/容器兜底）: %s", outer)
        finally:
            if acquired and sem is not None:
                with contextlib.suppress(Exception):
                    sem.release()

    try:
        asyncio.create_task(_recover())
    except Exception as ce:  # noqa: BLE001 - 无运行循环等极端场景
        logger.debug("[oom-recovery] 重载任务调度失败（忽略）: %s", ce)


def _store_generation_result(
    filename: str, idem_key: str | None, cache_key: str | None, idem_fingerprint: str | None = None
) -> None:
    """将一次成功生成的结果文件名写入缓存与幂等键（供后续命中短路）。

    Args:
        filename: 生成（含后处理）后的音频文件名（相对 SAVE_DIR）。
        idem_key: 请求携带的 Idempotency-Key（无则 None）。
        cache_key: 生成缓存键（缓存未启用则 None）。
        idem_fingerprint: 该次请求的内容指纹；缺指纹时不登记幂等键——
            只认字符串的幂等会把「换内容」误判成重试。
    """
    try:
        if idem_key and idem_fingerprint:
            _idempotency_store(idem_key, filename, idem_fingerprint)
    except Exception as ie:  # noqa: BLE001
        logger.debug("[idempotency] 写入异常（忽略）: %s", ie)
    try:
        if cache_key:
            cache = _get_generation_cache()
            if cache is not None:
                cache.put(cache_key, filename)
    except Exception as ce:  # noqa: BLE001
        logger.debug("[gen-cache] 写入异常（忽略）: %s", ce)


def _parse_bool_form(value: Any) -> bool:
    """解析表单 bool 值（兼容 "true"/"1"/"yes" 字符串）。

    Args:
        value: 表单原始值（str / bool / int）。

    Returns:
        bool 解析结果。
    """
    return str(value).lower() in ("true", "1", "yes")


def _merge_dialect(instruction: str, dialect: str) -> str:
    """将方言标签合并到指令文本前。

    Args:
        instruction: 原指令文本。
        dialect: 方言名称（需在 _DIALECT_NAMES 白名单内）。

    Returns:
        合并后的指令；方言不在白名单内则原样返回 instruction。
    """
    if dialect and dialect in _DIALECT_NAMES:
        return (dialect + "，" + instruction) if instruction.strip() else dialect
    return instruction


async def _execute_generation(
    request: Any,
    text: str,
    run_fn: Any,
    endpoint_name: str,
    voice_or_persona: str = "",
    model_type: str = "",
    engine: str = "voxcpm2",
    tempo_factor: float = 1.0,
    voice_enhancement: str = "false",
    target_lufs: float = -16.0,
    oom_retry: bool = True,
    degraded_fn: Any | None = None,
) -> HTMLResponse:
    """生成执行入口：获取 per-engine 信号量 → 加硬超时 → 调用实现函数。

    Args:
        request: FastAPI 请求对象。
        text: 生成文本。
        run_fn: 生成可调用（同步）。
        endpoint_name: 端点名称。
        voice_or_persona: 音色/角色名。
        model_type: 模型类型标签。
        engine: 引擎名。
        tempo_factor: 语速因子。
        voice_enhancement: 是否启用增强（"true"/"false" 字符串）。
        target_lufs: 目标响度 LUFS。
        oom_retry: 是否启用 OOM 降级重试。
        degraded_fn: 降级参数下的生成可调用。

    Returns:
        HTMLResponse（成功 200 / 失败 400）。
    """
    blocked = _ensure_content_safe(request, text)
    if blocked is not None:
        return blocked
    semaphore: asyncio.Semaphore = await _get_generation_semaphore(engine)
    try:
        await asyncio.wait_for(
            semaphore.acquire(),
            timeout=_gen_semaphore_timeout(),
        )
    except asyncio.TimeoutError:
        # 后端设计评估 P2-2：排队超时是客户端可重试的过载信号，返回 429 + Retry-After。
        # 此前返回 503，语义不准确（503 应保留给服务端硬超时/不可用）。
        _record_generation_failure("timeout")
        return _error_html(
            request,
            "系统繁忙，请稍后再试（等待超时）",
            error_type="queue_timeout",
            status_code=429,
            headers={"Retry-After": "30"},
        )
    try:
        # E6-1 ROBUSTNESS: 为生成任务本身加硬超时，防止超长文本/死循环耗尽信号量池。
        # 注意：底层 torch 推理不响应 asyncio 取消，但 run_in_executor 的 Future
        # 可被 wait_for 取消（线程仍会跑完，但 HTTP 客户端会立即收到超时响应，
        # 信号量也会被释放，避免请求堆积）。
        return await asyncio.wait_for(
            _execute_generation_impl(
                request,
                text,
                run_fn,
                endpoint_name,
                voice_or_persona,
                model_type,
                engine,
                tempo_factor,
                voice_enhancement,
                target_lufs,
                oom_retry,
                degraded_fn,
            ),
            timeout=_gen_hard_timeout(),
        )
    except asyncio.TimeoutError:
        logger.error(f"{endpoint_name} 生成超时 (>{_gen_hard_timeout()}s)，文本长度={len(text)}")
        _log_generation(
            endpoint_name,
            text,
            engine,
            voice_or_persona,
            False,
            _gen_hard_timeout(),
            error_msg=f"generation timeout (>{_gen_hard_timeout()}s)",
        )
        # 运维稳定性评估 P1：超时纳入失败分类计数（timeout），/metrics 可见。
        _record_generation_failure("timeout")
        # 运维稳定性评估 P1：超时后主动清理 GPU 缓存（best-effort，后台线程执行，
        # 不阻塞错误响应）。若底层推理线程尚未结束，empty_cache 回收有限，
        # 但其结束后残留的临时音频文件由 lifespan 的 30 分钟周期清理任务兜底。
        try:
            asyncio.get_running_loop().create_task(asyncio.to_thread(free_gpu_memory))
        except Exception as ce:  # noqa: BLE001
            logger.debug("超时后显存清理调度失败（忽略）: %s", ce)
        return _error_html(
            request,
            f"生成超时（超过 {_gen_hard_timeout():.0f} 秒），请尝试缩短文本或减少并发",
            error_type="timeout",
            status_code=503,
            headers={"Retry-After": "60"},
        )
    finally:
        semaphore.release()


def _bind_request_id(request_id: str, fn: Any) -> Any:
    """把请求标识带进线程池线程后再执行 fn。

    `run_in_executor` 不会复制 ContextVar，而 RequestIDLogFilter 的回退读的是**发起线程**
    写过的线程本地镜像——池内线程两者都拿不到，于是 OOM 判定/退避/重试失败这些最需要
    归因的日志只能落成占位符。app_server 的后台线程与 model_manager_core 的加载线程
    已经用 set_request_id 显式发布过标识，这里对生成线程池段做同一件事。
    """

    def inner() -> Any:
        set_request_id(request_id)
        return fn()

    return inner


async def _execute_generation_impl(
    request: Any,
    text: str,
    run_fn: Any,
    endpoint_name: str,
    voice_or_persona: str = "",
    model_type: str = "",
    engine: str = "voxcpm2",
    tempo_factor: float = 1.0,
    voice_enhancement: str = "false",
    target_lufs: float = -16.0,
    oom_retry: bool = True,
    degraded_fn: Any | None = None,
) -> HTMLResponse:
    """生成核心实现：线程池执行同步 run_fn → 记录历史 → 后处理 → 返回 HTML。

    短路逻辑（在真正进入 GPU 推理前）：
        1. 幂等键：若请求携带 ``Idempotency-Key``、近期命中**且内容指纹一致**，
           直接复用上次结果文件；
        2. 生成缓存：若 ``generation.cache_enabled`` 且该 (引擎+文本+参数) 已缓存，
           复用既有音频文件，跳过 GPU 推理。

    Args:
        同 _execute_generation。

    Returns:
        HTMLResponse（成功 / OOM 降级成功 / 失败 / 幂等或缓存命中）。
    """
    # --- 短路 1：幂等键去重（防止客户端重试重复生成）---
    idem_key: str | None = None
    idem_fp: str | None = None
    try:
        idem_key = getattr(request, "headers", {}).get("Idempotency-Key") if hasattr(request, "headers") else None
        if idem_key:
            # 幂等只对「同一份活的重试」成立：除键以外再比内容指纹（覆盖引擎 / 文本 /
            # 音色 / 语速 / 增强 / 响度这些影响产物的维度），换内容就不算命中。
            # 指纹算不出时直接不启用幂等，退回真实生成，避免只认字符串的老口子。
            idem_fp = _build_generation_cache_key(
                engine, text, voice_or_persona, tempo_factor, voice_enhancement, target_lufs
            )
        if idem_key and idem_fp:
            hit_file = _idempotency_lookup(idem_key, idem_fp)
            if hit_file:
                logger.info("[idempotency] 命中幂等键，复用结果: %s", hit_file)
                _log_generation(endpoint_name, text, engine, voice_or_persona, True, 0.0)
                monitor = get_health_monitor()
                monitor.record_generation(success=True)
                return _success_html(hit_file, "生成成功（幂等命中）")
    except Exception as ide:  # noqa: BLE001
        logger.debug("[idempotency] 查询异常（忽略）: %s", ide)

    # --- 短路 2：生成结果缓存 ---
    cache_key: str | None = None
    try:
        cache = _get_generation_cache()
        if cache is not None:
            cache_key = _build_generation_cache_key(
                engine, text, voice_or_persona, tempo_factor, voice_enhancement, target_lufs
            )
            hit_file = cache.get(cache_key)
            if hit_file and os.path.isfile(hit_file if os.path.isabs(hit_file) else os.path.join(SAVE_DIR, hit_file)):
                logger.info("[gen-cache] 命中，复用结果: %s", hit_file)
                _log_generation(endpoint_name, text, engine, voice_or_persona, True, 0.0)
                monitor = get_health_monitor()
                monitor.record_generation(success=True)
                return _success_html(hit_file, "生成成功（缓存命中）")
    except Exception as ce:  # noqa: BLE001
        logger.debug("[gen-cache] 查询异常（忽略）: %s", ce)

    loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
    start_time: float = time.monotonic()
    # 线程池不继承请求上下文：先把当前请求标识取下来，再随任务一起带进池内线程，
    # 否则下面 OOM/退避/重试失败的日志全部归不到本次请求。
    _exec_request_id = get_request_id()
    try:
        if oom_retry:
            result, msg, degraded_note = await loop.run_in_executor(
                None,
                _bind_request_id(
                    _exec_request_id,
                    lambda: _run_with_oom_retry(run_fn, endpoint_name, degraded_fn=degraded_fn),
                ),
            )
        else:
            result, msg = await loop.run_in_executor(None, _bind_request_id(_exec_request_id, run_fn))
            degraded_note = None
        duration: float = time.monotonic() - start_time
        if result is None:
            _log_generation(endpoint_name, text, engine, voice_or_persona, False, duration, error_msg=msg)
            _record_generation_failure("other", duration)
            return _error_html(request, msg)
        # --- P2-3: bad_case_retry 质量检测接入生成管线 ---
        # 此前 bad_case_retry 模块有完整测试但零生产调用（死代码）。
        # 此处接入 detect_failure_type：生成成功后对音频做静音/过短/爆音/重复检测，
        # 命中则记录 bad_case 指标 + warning 日志（不自动重试：run_fn 为参数闭包，
        # 调参重试需重构生成函数签名，风险较高，留待后续迭代）。
        bad_case_note: str | None = None
        try:
            if isinstance(result, tuple) and len(result) >= 2 and hasattr(result[0], "shape"):
                from ...bad_case_retry import detect_failure_type

                _wav = result[0]
                _sr = int(result[1]) if len(result) >= 2 else 48000
                _has_fail, _ftype, _reason = detect_failure_type(_wav, _sr)
                if _has_fail:
                    bad_case_note = f"质量检测: {_reason}"
                    logger.warning("[bad-case] %s 引擎=%s 类型=%s", endpoint_name, engine, _ftype.value)
                    _record_generation_failure("bad_case", duration)
        except Exception as bce:  # noqa: BLE001
            logger.debug("[bad-case] 质量检测异常（忽略）: %s", bce)
        is_degraded: bool = degraded_note is not None
        _log_generation(endpoint_name, text, engine, voice_or_persona, True, duration, is_degraded=is_degraded)
        _time_estimator.record(len(text), duration, engine, segment_count=1)
        if isinstance(result, tuple) and len(result) >= 3:
            audio_path: str = result[2] if os.path.isabs(result[2]) else os.path.join(SAVE_DIR, result[2])
            await asyncio.to_thread(
                _record_to_history_db,
                filepath=audio_path,
                text=text,
                engine=engine,
                duration=duration,
                model_type=model_type,
                output_format="wav",
                is_success=True,
            )
        monitor = get_health_monitor()
        monitor.record_generation(success=True)
        # 运维稳定性评估 P1：成功耗时入直方图（支撑 p95 / 30s SLO 尾部判定）。
        monitor.record_latency(duration)
        filename: str = result[2]
        pp_voice_enhancement: bool = _parse_bool_form(voice_enhancement)
        filename = await asyncio.to_thread(
            _apply_post_processing_to_file, filename, tempo_factor, pp_voice_enhancement, target_lufs
        )
        # 写回生成缓存 / 幂等缓存（命中即可复用本次结果文件，跳过下次 GPU 推理）
        _store_generation_result(filename, idem_key, cache_key, idem_fp)
        if degraded_note:
            return _partial_success_html(filename, msg, degraded_note)
        if bad_case_note:
            return _partial_success_html(filename, msg, bad_case_note)
        return _success_html(filename, msg)
    except Exception as e:  # noqa: BLE001
        duration = time.monotonic() - start_time
        _gen_log = logger.info if isinstance(e, GenerationCancelledError) else logger.error
        _gen_log(f"{endpoint_name} generation failed: {e}")
        _log_generation(endpoint_name, text, engine, voice_or_persona, False, duration, error_msg=str(e))
        error_type: str = "general"
        metric_type: str = "other"
        if isinstance(e, OOMRetryExhaustedError) or is_oom_error(e):
            error_type = "oom"
            metric_type = "oom"
            # 运维稳定性评估 P1-4：OOM（含重试耗尽）后调度受控自动重载。
            # 冷却窗口内的重复 OOM 不会反复触发；调度失败不影响错误响应。
            _schedule_oom_auto_recovery(endpoint_name)
        elif isinstance(e, ValueError):
            error_type = "validation"
            metric_type = "param"
        # 运维稳定性评估 P1：失败进入监控器（此前失败从不调用 record_generation，
        # success_rate 恒为 100%，SLO 侧存在系统性盲区）。
        _record_generation_failure(metric_type, duration)
        return _error_html(request, _safe_error_msg(e), error_type=error_type)


async def validate_audio_upload(
    file: UploadFile,
    max_size_mb: int = MAX_AUDIO_SIZE_MB,
    supported_formats: set = SUPPORTED_AUDIO_FORMATS,
) -> tuple[bool, str]:
    """验证上传的音频文件扩展名和大小。

    Args:
        file: FastAPI UploadFile。
        max_size_mb: 最大文件大小（MB）。
        supported_formats: 允许的扩展名集合。

    Returns:
        (is_valid, error_message)：error_message 为空串表示验证通过。
    """
    if not file or not file.filename:
        return False, "未选择音频文件"

    ext: str = os.path.splitext(file.filename)[1].lower()
    if ext not in supported_formats:
        return False, f"不支持的音频格式: {ext}，支持: {', '.join(sorted(supported_formats))}"

    try:
        content: bytes = await file.read()
        await file.seek(0)
        size_mb: float = len(content) / (1024 * 1024)
        if size_mb > max_size_mb:
            return False, f"音频文件过大: {size_mb:.1f}MB，最大支持: {max_size_mb}MB"
    except (OSError, ValueError) as read_err:
        logger.warning(f"读取音频文件失败: {read_err}")
        return False, f"读取音频文件失败: {read_err}"

    # P0 安全修复：写盘前执行魔术字节校验（fail-closed 白名单模式）
    from ..audio import _validate_audio_content

    if not _validate_audio_content(content[:16], ext):
        return False, f"音频文件内容与声明格式不匹配（{ext}），可能为伪装文件"

    return True, ""


def validate_text_input(
    text: str,
    max_length: int = MAX_TEXT_LENGTH_DEFAULT,
    field_name: str = "文本",
) -> tuple[bool, str]:
    """验证文本输入非空且长度合法。

    Args:
        text: 原始文本。
        max_length: 最大字符数。
        field_name: 错误消息中显示的字段名（默认"文本"）。

    Returns:
        (is_valid, error_message)。
    """
    if not text or not text.strip():
        return False, f"请输入{field_name}"

    if len(text) > max_length:
        return False, f"{field_name}过长: {len(text)}字，最大支持: {max_length}字"

    return True, ""


async def load_reference_audio(
    request: Any,
    file: UploadFile,
    output_dir: str,
    prefix: str = "ref",
) -> tuple[str | None, str]:
    """校验并保存参考音频文件到指定目录。

    Args:
        request: FastAPI 请求（当前未直接使用，保留以对齐签名）。
        file: FastAPI UploadFile。
        output_dir: 目标输出目录。
        prefix: 文件名前缀（默认 "ref"）。

    Returns:
        成功: (绝对路径, "")
        失败: (None, 错误信息)
    """
    is_valid, error = await validate_audio_upload(file)
    if not is_valid:
        return None, error

    try:
        content: bytes = await file.read()
        # P1-2：客户端 multipart filename 不可信，必须用 basename + 随机前缀收敛，
        # 与 save_uploaded_audio / path_guard 的路径安全口径一致。
        safe_basename: str = os.path.basename(file.filename or "")
        safe_basename = "".join(c for c in safe_basename if c not in ("/", "\\", "\x00"))
        filename: str = f"{prefix}_{uuid.uuid4().hex[:12]}_{safe_basename}"
        filepath: str = os.path.join(output_dir, filename)

        os.makedirs(output_dir, exist_ok=True)
        async with aiofiles.open(filepath, "wb") as f:
            await f.write(content)

        return filepath, ""
    except (OSError, PermissionError) as save_err:
        logger.error(f"保存参考音频失败: {save_err}")
        return None, f"保存参考音频失败: {save_err}"
