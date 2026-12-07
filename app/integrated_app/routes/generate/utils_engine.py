# SPDX-FileCopyrightText: Copyright (c) 2024-2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS-03：``routes/generate/utils`` 拆分模块。"""

from __future__ import annotations

from ...config import _load_yaml_config
from ...licensing import commercial_allowed, commercial_mode_enabled, license_for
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


def _migrate_legacy_history_db_if_needed() -> None:
    """REFACTOR: [S-R4] 一次性迁移 legacy history.db 到统一位置。

    Root Cause:
        原 _get_history_db() 调用 create_history_db(SAVE_DIR) 创建独立实例，
        数据库路径为 {SAVE_DIR}/history.db (即 outputs/history.db)。
        而全局单例 get_history_db() 的路径为 {ROOT_DIR}/data/history.db。
        两个独立的 HistoryDatabase 实例操作不同的 SQLite 文件，导致：
        - 生成路由写入 outputs/history.db
        - 历史/音频页面读取 data/history.db
        - 用户看不到刚生成的历史记录（P0 数据一致性 Bug）

    Fix:
        统一使用 get_history_db() 全局单例。首次调用本函数时执行一次性迁移：
        1. 检查 legacy 路径是否存在 outputs/history.db
        2. 读取所有记录，用 insert_batch 合并到统一数据库（INSERT OR REPLACE 去重）
        3. 迁移成功后将 legacy 文件重命名为 .migrated_{timestamp}，防止再次迁移
        4. 幂等：已迁移则跳过；失败不阻塞应用启动（仅记录警告日志）

    Safety:
        - threading.Lock 保护，防止多线程并发触发
        - 双重检查 _legacy_history_migrated 标志位
        - 所有文件操作包裹 try/except，失败不影响主流程
    """
    global _legacy_history_migrated
    if _legacy_history_migrated:
        return

    with _legacy_migration_lock:
        if _legacy_history_migrated:
            return

        try:
            if not os.path.exists(_LEGACY_HISTORY_DB_PATH):
                _legacy_history_migrated = True
                return

            # 空文件直接重命名，避免后续无谓的读取
            try:
                if os.path.getsize(_LEGACY_HISTORY_DB_PATH) == 0:
                    try:
                        os.rename(_LEGACY_HISTORY_DB_PATH, f"{_LEGACY_HISTORY_DB_PATH}.empty")
                        logger.info("[S-R4] 检测到空的 legacy history.db，已重命名为 .empty")
                    except OSError as rename_err:
                        logger.debug(f"[S-R4] 重命名空 legacy 文件失败: {rename_err}")
                    _legacy_history_migrated = True
                    return
            except OSError as size_err:
                logger.debug(f"[S-R4] 获取 legacy 文件大小失败: {size_err}")
                _legacy_history_migrated = True
                return

            # 读取 legacy 数据库所有记录
            legacy_conn = sqlite3.connect(_LEGACY_HISTORY_DB_PATH)
            legacy_conn.row_factory = sqlite3.Row
            try:
                cursor = legacy_conn.execute("SELECT * FROM generation_history")
                rows = cursor.fetchall()
            except sqlite3.DatabaseError as read_err:
                logger.warning(f"[S-R4] 读取 legacy history.db 失败: {read_err}")
                _legacy_history_migrated = True
                return
            finally:
                with _suppress_os_errors():
                    legacy_conn.close()

            if not rows:
                # 空数据库（无记录），直接重命名
                try:
                    os.rename(_LEGACY_HISTORY_DB_PATH, f"{_LEGACY_HISTORY_DB_PATH}.migrated")
                    logger.info("[S-R4] legacy history.db 无记录，已重命名为 .migrated")
                except OSError as rename_err:
                    logger.debug(f"[S-R4] 重命名空 legacy 文件失败: {rename_err}")
                _legacy_history_migrated = True
                return

            # 转换为 dict 列表（sqlite3.Row 转 dict）
            records: list[dict[str, Any]] = [dict(row) for row in rows]

            # 写入目标数据库（get_history_db 全局单例）
            # insert_batch 内部使用 INSERT OR REPLACE，filepath UNIQUE 约束保证去重
            target_db = get_history_db()
            count: int = target_db.insert_batch(records)

            # 迁移成功，重命名旧文件（带时间戳防止冲突）
            migrated_path: str = f"{_LEGACY_HISTORY_DB_PATH}.migrated_{int(time.time())}"
            try:
                os.rename(_LEGACY_HISTORY_DB_PATH, migrated_path)
            except OSError as rename_err:
                logger.debug(f"[S-R4] 重命名 legacy 文件失败（迁移已完成）: {rename_err}")

            logger.info(
                f"[S-R4] 已迁移 {count} 条历史记录从 legacy history.db ({_LEGACY_HISTORY_DB_PATH}) 到统一数据库"
            )
        except Exception as migrate_err:  # noqa: BLE001
            # 任何异常都不阻塞应用启动
            logger.warning(f"[S-R4] 迁移 legacy history.db 失败: {migrate_err}（不影响应用启动）")
        finally:
            _legacy_history_migrated = True


class _suppress_os_errors:
    """E4: 上下文管理器，抑制 OSError（用于资源清理的 finally 块）。"""

    def __enter__(self) -> _suppress_os_errors:
        return self

    def __exit__(
        self,
        exc_type: type | None,
        exc_val: BaseException | None,
        exc_tb: Any | None,
    ) -> bool:
        return exc_type is not None and issubclass(exc_type, OSError)


def _check_engine_ready(
    request: Any,
    engine_name: str | None = None,
) -> HTMLResponse | None:
    """检查当前引擎是否已加载，未就绪时返回 HTML 错误片段。

    Args:
        request: FastAPI 请求对象（用于访问 app.state.templates）。
        engine_name: 显式引擎名（None 则用 registry.current_engine）。

    Returns:
        未就绪时返回 HTMLResponse（400），就绪时返回 None。
    """
    from ...model_registry import registry

    if engine_name is None:
        engine_name = registry.current_engine

    # TTS-01：商用闸门放在生成守卫最前，覆盖所有走 pre_validate/_check_engine_ready
    # 的生成端点，避免只过滤 /api/engines/list、却仍能直连 /api/generate/* 绕过。
    if commercial_mode_enabled() and engine_name and not commercial_allowed(engine_name):
        info = license_for(engine_name)
        return _error_html(
            request,
            f"商用模式已开启：引擎 {engine_name} 的许可为 {info['license']}，不允许商用。"
            "请切换到已授权引擎，或关闭 TTS_COMMERCIAL_MODE。",
            error_type="license_blocked",
            engine_id=engine_name,
            status_code=403,
        )

    def _not_ready_html(need_engine: str) -> HTMLResponse:
        """未就绪提示：说清「要哪个引擎 / 现在加载的是哪个 / 下一步做什么」。

        以前只会说「X 模型未加载，请先加载模型」，但在**页面与引擎不匹配**这个场景里
        这句话是误导的：引擎确实加载了，只是不是这一页要的那个，用户照提示去加载反而
        会把当前引擎卸掉（GOTCHAS #131）。
        """
        if registry.voxcpm_model is not None:
            loaded: str | None = "voxcpm2"
        elif registry.indextts2_engine is not None:
            # indextts2 与 indextts20 共用同一个引擎对象，用 current_engine 区分 2.5 / 2.0
            loaded = registry.current_engine if registry.current_engine in ("indextts2", "indextts20") else "indextts2"
        else:
            # 通用新式引擎（breeze-tts2 等）：registry 无专属槽位，按当前引擎实例判定
            _cur = registry.current_engine
            loaded = _cur if _cur and registry.get_engine_instance(_cur) is not None else None
        need = registry.get_engine_display_name(need_engine)
        if loaded and loaded != need_engine:
            have = registry.get_engine_display_name(loaded)
            msg = (
                f"这一页需要 {need}，但当前加载的是 {have}。"
                f"请改用侧栏「{have}」分组下的对应功能页；"
                f"确实要用 {need}，就点顶部的 {need} 切换（会自动卸载 {have}）。"
            )
        else:
            msg = f"{need} 模型未加载，请先加载模型"
        return _error_html(request, msg, error_type="engine_not_ready", engine_id=need_engine)

    if engine_name in ("indextts2", "indextts20"):
        if registry.indextts2_engine is None:
            return _not_ready_html(engine_name)
    elif engine_name == "voxcpm2":
        if registry.voxcpm_model is None:
            return _not_ready_html("voxcpm2")
    else:
        # 通用新式引擎（breeze-tts2 等）：registry._engines 无专属槽位，
        # 按 set_engine_loaded 登记的实例是否存在判就绪（实例化即已加载）。
        if engine_name is None:
            return _not_ready_html("voxcpm2")
        if registry.get_engine_instance(engine_name) is None:
            if _is_weightless_engine(engine_name):
                # 无权重引擎（requires_gpu=False 且 vram_gb=0，如 edge-tts）：
                # 没有「加载」概念，守卫放行；真实可用性（依赖在场/网络可达）
                # 由生成路径验证并给出可区分错误（阶段 4 D-2 收口）。
                return None
            return _not_ready_html(engine_name)
    return None


class EdgeTTSFallbackUnavailableError(RuntimeError):
    """降级目标 Edge-TTS 不可用（依赖缺失 / 网络失败 / 无音频块）。"""


def _is_weightless_engine(engine_name: str) -> bool:
    """判定引擎是否为「无权重引擎」（requires_gpu=False 且 vram_gb=0）。

    只有这类引擎（当前即 edge-tts）才允许在未加载实例时通过生成守卫；
    带权重引擎（含 requires_gpu=False 但有本地权重的 voicebox）不受此放宽影响。
    配置查询失败时保守返回 False（主引擎路径守卫行为不变）。
    """
    try:
        eng = get_config().pydantic_config.models.engines.get(engine_name)
        return bool(eng is not None and not eng.requires_gpu and float(eng.vram_gb) == 0.0)
    except Exception:  # noqa: BLE001 - 配置异常时不得放宽守卫
        return False


def _engine_model_files_present(engine_name: str) -> bool:
    """判定引擎权重目录（config model_dir + pretrained 根）在磁盘上是否存在。

    无法判定（配置缺失/引擎未知）时保守返回 True（不触发降级）。
    """
    try:
        raw_cfg = _load_yaml_config() or {}
        eng = (raw_cfg.get("models") or {}).get("engines") or {}
        model_dir = str((eng.get(engine_name) or {}).get("model_dir") or "")
        if not model_dir:
            return True
        from ...config import get_pretrained_dir

        return os.path.isdir(os.path.join(get_pretrained_dir(), model_dir))
    except Exception:  # noqa: BLE001 - 判定失败时不触发降级
        return True


def _main_engine_unavailable(engine_name: str) -> bool:
    """判定主引擎（带权重引擎）当前是否「想加载也加载不了」（自动降级触发判据）。

    语义边界（阶段 4 实测修正）：**未加载 ≠ 不可用**。用户尚未加载模型是常态，
    此时必须维持原 engine_not_ready 提示；只有「未加载 且 权重目录在磁盘缺失」
    （注入坏 model_dir / 权重被移除）才视为不可用并触发降级。
    无权重引擎恒返回 False（它们不是降级的触发方）。
    """
    if _is_weightless_engine(engine_name):
        return False
    try:
        from ...model_registry import registry

        if engine_name in ("indextts2", "indextts20"):
            if registry.indextts2_engine is not None:
                return False
        elif engine_name == "voxcpm2":
            if registry.voxcpm_model is not None:
                return False
        elif registry.get_engine_instance(engine_name) is not None:
            return False
    except Exception:  # noqa: BLE001 - registry 异常时保守按不可用处理
        return True
    return not _engine_model_files_present(engine_name)


async def _synthesize_edge_tts_wav(text: str, lang: str = "zh") -> tuple[str, int]:
    """降级 seam：用 Edge-TTS 合成并落盘，返回 (文件名, 字节数)。

    格式事实（2026-11-01 实测）：edge-tts 7.3.1 的 ``Communicate`` 已移除
    ``output_format`` 参数（传入即 TypeError，引擎层回退默认），**恒产出 MP3**，
    故产物扩展名为 ``.mp3``、判据=字节数>0 + MP3 帧头（RIFF/WAV 不可用）。
    依赖缺失 / 网络失败 / 零音频块 → 抛 ``EdgeTTSFallbackUnavailableError``
    （调用方转成可区分的 ``fallback_failed`` 错误，不得假成功）。

    测试通过 monkeypatch 本函数模拟成功与失败（离线、无网络依赖）。
    """
    try:
        from ...engines.edge_tts_engine import EdgeTTSEngine
    except Exception as exc:  # noqa: BLE001 - 引擎模块导入失败
        raise EdgeTTSFallbackUnavailableError(f"edge-tts 引擎模块不可用: {exc}") from exc
    engine = EdgeTTSEngine()
    chunks: list[bytes] = []
    try:
        async for data, _msg in engine.generate_streaming(text, lang=lang):
            if data:
                chunks.append(bytes(data))
    except EdgeTTSFallbackUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001 - 网络/服务侧失败统一归为降级不可用
        raise EdgeTTSFallbackUnavailableError(f"edge-tts 合成失败: {exc}") from exc
    if not chunks:
        raise EdgeTTSFallbackUnavailableError("edge-tts 未返回任何音频块")
    payload = b"".join(chunks)
    filename = f"edge_tts_fallback_{int(time.time() * 1000)}.mp3"
    out_path = os.path.join(SAVE_DIR, filename)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as fh:
        fh.write(payload)
    return filename, len(payload)


async def _maybe_edge_tts_fallback(need_engine: str, text: str) -> JSONResponse | None:
    """主引擎不可用时的自动降级入口（阶段 4 D-2）。

    返回值语义：
        - ``JSONResponse(200)``：降级成功，body 含 ``degraded`` 字段（可区分标记）；
        - ``JSONResponse(503)``：降级尝试失败，``error_type=fallback_failed``
          （与主引擎故障 ``engine_not_ready`` 可区分，不假成功）；
        - ``None``：主引擎并非不可用（调用方沿用原错误路径，守卫行为不变）。
    """
    if not _main_engine_unavailable(need_engine):
        return None
    if commercial_mode_enabled():
        return JSONResponse(
            status_code=403,
            content={
                "status": "error",
                "error_type": "license_blocked",
                "detail": (
                    f"商用模式已开启，主引擎 {need_engine} 不可用时禁止降级到 "
                    f"{license_for('edge-tts')['license']} 的 Edge-TTS。"
                ),
            },
        )
    try:
        _filename, size_bytes = await _synthesize_edge_tts_wav(text)
    except EdgeTTSFallbackUnavailableError as exc:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "error_type": "fallback_failed",
                "detail": f"主引擎 {need_engine} 不可用，且降级目标 edge-tts 也失败: {exc}",
                "degraded": {"from": need_engine, "to": "edge-tts", "attempted": True},
            },
        )
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "filename": _filename,
            "size_bytes": size_bytes,
            "engine": "edge-tts",
            "degraded": {"from": need_engine, "to": "edge-tts", "reason": "main_engine_unavailable"},
        },
    )


def _record_to_history_db(
    filepath: str,
    text: str,
    engine: str,
    duration: float,
    model_type: str | None = None,
    model_size: str | None = None,
    persona_name: str | None = None,
    output_format: str = "wav",
    is_success: bool = True,
    error_msg: str | None = None,
    audio_duration: float = 0.0,
    engine_version: str = "",
    persona_version: str = "",
    vram_peak_mb: float = 0.0,
) -> None:
    """将单次生成结果写入 history_db。

    Args:
        filepath: 音频绝对路径。
        text: 生成文本（前 100 字存入预览）。
        engine: 引擎标识。
        duration: 生成耗时（秒）。
        model_type: 模型类型（可选）。
        model_size: 模型大小标签（可选）。
        persona_name: 音色名称（可选）。
        output_format: 输出文件格式（默认 wav）。
        is_success: 本次是否生成成功。
        error_msg: 失败原因（仅 is_success=False 时使用）。
        audio_duration: 生成音频时长（秒），用于计算 RTF（实时率 = 生成耗时 / 音频时长）。
        engine_version: 引擎模型版本标识（Q3-8 血缘扩展）。
        persona_version: 音色版本标识（Q3-8 血缘扩展）。
        vram_peak_mb: 本次生成期间 GPU 显存峰值（MB）（Q3-8 血缘扩展）。
    """
    # S-R4: 首次调用时执行一次性 legacy 数据库迁移（幂等）
    _migrate_legacy_history_db_if_needed()

    try:
        # S-R4: 统一使用全局单例 get_history_db()，消除多实例路径不一致问题
        db = get_history_db()
        filename: str = os.path.basename(filepath) if filepath else ""
        file_size: int = os.path.getsize(filepath) if filepath and os.path.exists(filepath) else 0
        db.insert(
            {
                "filename": filename,
                "filepath": filepath or "",
                "created_at": datetime.now().isoformat(),
                "file_size_bytes": file_size,
                "duration_seconds": round(duration, 2),
                "text_preview": text[:100] if text else "",
                "engine": engine,
                "model_type": model_type,
                "model_size": model_size,
                "persona_name": persona_name,
                "output_format": output_format,
                "is_success": is_success,
                "error_msg": error_msg,
                "rtf": round(duration / audio_duration, 4) if audio_duration > 0 else None,
                "engine_version": engine_version,
                "persona_version": persona_version,
                "vram_peak_mb": vram_peak_mb,
            }
        )
    except Exception as e:  # noqa: BLE001
        logger.debug(f"历史记录数据库写入失败: {e}")
