# SPDX-FileCopyrightText: 2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS_MultiModel FastAPI 应用核心入口模块。

架构说明：
    本模块负责创建 FastAPI 应用实例、管理应用生命周期（lifespan）、
    注册中间件（RequestID/CORS/CSRF/APIAuth/error_handler）、
    通过 pkgutil 自动发现并挂载路由、配置静态文件服务和模板引擎。

启动链路：
    start.bat → app/clean_launch.py → app/integrated_app/app_server.py
    → uvicorn.run(create_app()) → lifespan(startup) → 路由自动注册 → 服务监听

硬约束（AGENTS.md（本地维护、不随仓库分发） §6）：
    - workers=1：GPU 单 Worker 串行，避免并发显存爆炸
    - server.auto_load_model=true：lifespan startup 阶段自动预加载模型
    - 模型加载失败不阻止应用启动：用户可手动在 Settings 页加载模型
"""

import asyncio
import contextlib
import importlib
import logging
import os
import pkgutil
import threading
import time
from collections.abc import AsyncGenerator
from logging.handlers import RotatingFileHandler
from typing import Any

import uvicorn
from fastapi import FastAPI, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.gzip import GZipMiddleware

from .auth import APIAuthMiddleware
from .exceptions import TTSError, ValidationError
from .family_health import install_healthz
from .middleware.csrf import CSRFMiddleware
from .middleware.error_handler import (
    generic_error_handler,
    tts_error_handler,
    validation_error_handler,
)
from .middleware.rate_limit import RateLimitMiddleware
from .middleware.request_id import RequestIDLogFilter, RequestIDMiddleware
from .middleware.security_headers import SecurityHeadersMiddleware
from .model_registry import EngineName

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(os.path.dirname(_BASE_DIR))
logger = logging.getLogger("tts_multimodel")

_event_loop: asyncio.AbstractEventLoop | None = None


def _set_event_loop(loop: asyncio.AbstractEventLoop | None) -> None:
    """Store the running event loop for cross-thread state updates.

    Args:
        loop: 当前运行的 asyncio 事件循环，None 表示清除引用。
    """
    global _event_loop
    _event_loop = loop


# --- Cache-aware StaticFiles (P1-1: 差异化缓存策略，来源：Seedvr2) ---

# CSS/JS：开发时经常改，不缓存
_NO_CACHE_EXTENSIONS: set[str] = {
    ".html",
    ".json",
    ".css",
    ".js",
    ".map",
}

# 字体：几乎不变，缓存 30 天 (2592000 秒)
_FONT_EXTENSIONS: set[str] = {
    ".woff2",
    ".woff",
    ".ttf",
    ".eot",
    ".otf",
}

# 图片：缓存 1 天 (86400 秒)
_IMAGE_EXTENSIONS: set[str] = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".ico",
    ".webp",
}


class CachedStaticFiles(StaticFiles):
    """StaticFiles subclass with differentiated Cache-Control headers (P1-1).

    Strategy (来源：Seedvr2 VersionedStaticFiles):
    - 带 ``?v=`` 版本参数（base.html 全部资源都带）的 CSS/JS/字体/图片：
      ``public, max-age=31536000, immutable`` —— URL 变了才取新文件，没变就不回源
    - 未带版本的 CSS / JS / HTML / JSON: ``no-cache, must-revalidate``（开发时经常改）
    - Fonts (.woff2 / .woff / .ttf / .eot / .otf): ``public, max-age=2592000`` (缓存 30 天)
    - Images (.png / .jpg / .jpeg / .gif / .svg / .ico / .webp): ``public, max-age=86400`` (缓存 1 天)
    - Other: 保持默认（不加 Cache-Control 头）

    P0-2：版本串由 app/integrated_app/asset_version.py 生成（config.version + 静态资源指纹），
    同一次构建内稳定、文件一改就变，所以 ``immutable`` 不会把旧文件钉死在浏览器里。
    """

    async def get_response(self, path: str, scope: dict[str, Any]) -> Response:
        """重写父类 StaticFiles.get_response，根据文件类型添加差异化 Cache-Control 头。

        Args:
            path: 请求的静态文件路径。
            scope: ASGI scope 字典。

        Returns:
            Response: 添加了差异化 Cache-Control 头的 HTTP 响应。
        """
        response = await super().get_response(path, scope)
        if hasattr(response, "headers") and response.status_code == 200:
            ext = os.path.splitext(path)[1].lower()
            raw_qs = scope.get("query_string") or b""
            qs = raw_qs.decode("latin-1", "ignore") if isinstance(raw_qs, (bytes, bytearray)) else str(raw_qs)
            versioned = any(part.split("=", 1)[0] == "v" for part in qs.split("&") if part)
            if versioned and ext != ".html" and ext in _NO_CACHE_EXTENSIONS | _FONT_EXTENSIONS | _IMAGE_EXTENSIONS:
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                with contextlib.suppress(KeyError):
                    del response.headers["Pragma"]
                return response
            if ext in _NO_CACHE_EXTENSIONS:
                response.headers["Cache-Control"] = "no-cache, must-revalidate"
                response.headers["Pragma"] = "no-cache"
            elif ext in _FONT_EXTENSIONS:
                response.headers["Cache-Control"] = "public, max-age=2592000"
            elif ext in _IMAGE_EXTENSIONS:
                response.headers["Cache-Control"] = "public, max-age=86400"
        return response


class _JsonLogFormatter(logging.Formatter):
    """将日志记录序列化为单行 JSON（便于 Loki/ELK 采集，12-Factor XI）。

    保留与文本格式等价的字段：time / level / logger / request_id / pid / tid / message。
    """

    def format(self, record: logging.LogRecord) -> str:
        import json
        from datetime import datetime, timezone

        log_record = {
            "time": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "pid": record.process,
            "tid": record.thread,
            "message": record.getMessage(),
        }
        if record.exc_info:
            log_record["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(log_record, ensure_ascii=False)


def setup_logging() -> None:
    """配置日志：控制台 + 按大小轮转的文件（单文件 10MB，保留 3 个备份）。

    日志级别与路径支持环境变量覆盖（优先级高于默认值）：
    - ``LOG_LEVEL``：DEBUG / INFO / WARNING / ERROR
    - ``LOG_PATH``：日志文件路径，默认 ``<项目根>/logs/app.log``

    统一格式：时间戳 + 级别 + 进程/线程 + 模块位置 + 请求ID + 消息，
    便于生产环境按 request_id 做链路追踪、按 filename:lineno 快速定位。
    """
    root_logger = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        return

    # 日志路径：环境变量 LOG_PATH 优先，否则使用项目根 logs/app.log
    log_path = os.environ.get("LOG_PATH", os.path.join(_PROJECT_ROOT, "logs", "app.log"))
    log_dir = os.path.dirname(log_path)
    os.makedirs(log_dir, exist_ok=True)

    # 日志级别：环境变量 LOG_LEVEL 优先，默认 INFO
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    log_level = getattr(logging, level_name, logging.INFO)

    # 结构化日志：TTS_LOG_FORMAT=json 时输出 JSON 便于集中采集（12-Factor XI）
    if os.environ.get("TTS_LOG_FORMAT", "text").lower() == "json":
        formatter: logging.Formatter = _JsonLogFormatter()
    else:
        formatter = logging.Formatter(
            "[%(asctime)s] [%(levelname)s] [PID:%(process)d TID:%(thread)d] "
            "[%(name)s:%(filename)s:%(lineno)d] [req=%(request_id)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    # 控制台输出（开发/调试时可见）
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(RequestIDLogFilter())
    root_logger.addHandler(stream_handler)

    # 文件输出（按大小轮转）
    # 运维稳定性评估 P2：轮转参数改为消费 config.yaml（此前硬编码 10MB/3，
    # 改配置无效——配置漂移）。读取失败时回退内置默认值，保证启动不依赖配置可用性。
    _rot_size_mb, _rot_count = 10, 3
    try:
        from .config import _load_yaml_config

        _log_cfg = (_load_yaml_config() or {}).get("logging") or {}
        _rot_size_mb = int(_log_cfg.get("file_size_mb") or 10)
        _rot_count = int(_log_cfg.get("file_count") or 3)
    except Exception:  # noqa: BLE001
        pass
    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=_rot_size_mb * 1024 * 1024,
        backupCount=_rot_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(RequestIDLogFilter())
    root_logger.addHandler(file_handler)

    # 无条件设置根 logger 级别（默认 root 为 WARNING，会过滤 INFO 日志）
    root_logger.setLevel(log_level)


def _discover_routes(package_name: str = ".routes") -> list[str]:
    """使用 pkgutil 递归发现路由模块名列表。

    通过 ``pkgutil.walk_packages`` 遍历指定包下的所有模块和子包，
    返回完整的相对模块名列表（不含 router 实例提取）。
    实际的模块导入和 router 提取由调用方在 try/except 中执行。

    Why 传 package=__package__:
        相对导入路径（如 ``.routes.api.persona``）需要包上下文才能正确解析。
        不传 ``package`` 参数会导致 ``importlib.import_module`` 抛出
        ``ImportError: attempted relative import with no known parent package``。

    Args:
        package_name: 要扫描的包路径，默认 ``.routes`` 相对当前包。

    Returns:
        已发现的模块相对路径列表，例如 ``["routes.pages", "routes.api.model"]``。
    """
    discovered: list[str] = []
    try:
        base_pkg = importlib.import_module(package_name, package=__package__)
    except ImportError as e:
        logger.warning(f"[路由发现] 导入基础包 {package_name} 失败: {e}")
        return discovered

    if not hasattr(base_pkg, "__path__"):
        return discovered

    for _importer, modname, _ispkg in pkgutil.walk_packages(
        base_pkg.__path__,
        prefix=base_pkg.__name__ + ".",
    ):
        try:
            discovered.append(modname)
        except Exception as e:
            logger.warning(f"[路由发现] 记录模块名 {modname} 失败: {e}")
            continue

    return discovered


async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """FastAPI 生命周期上下文管理器（async contextmanager 风格）。

    Startup 阶段（进入 ``yield`` 前）：
        1. 捕获当前事件循环引用，供后台线程安全调度协程
        2. 初始化 app.state 模型加载状态
        3. 同步历史记录数据库（history_db.sync_from_filesystem）
        4. 加载声明式引擎规格（load_engine_specs_from_config）
        5. 预热 Persona 缓存（如可用）
        6. 若 auto_load_model=true，后台线程预加载模型
        7. 启动 HealthMonitor 健康监控线程

    Shutdown 阶段（离开 ``yield`` 后）：
        1. 先 unload 所有模型（模型卸载会触发 history 写入）
        2. 再关闭 history_db 连接池（确保写入完成后再关 DB）
        3. 清理临时文件目录

    Why 先 unload 模型再 close_all DB：
        模型卸载流程（``model_manager.unload_all``）会将最终推理状态、
        显存释放记录等写入 history 数据库。如果先关闭 DB 连接池，
        这些写入会抛异常并丢失审计日志。

    Args:
        app: FastAPI 应用实例。

    Yields:
        None: 应用运行期间挂起，直到接收到 shutdown 信号。
    """
    _set_event_loop(asyncio.get_running_loop())

    app.state.models_ok = False
    app.state.model_loading = False
    app.state.model_load_progress = "等待手动加载模型"

    # P0-3: 核心模块完整性自校验 (CWE-912 防御，来源：Seedvr2)
    # 在 HistoryDB 初始化之前、config 加载之后执行
    # 自检失败默认只告警不阻塞启动（避免误伤）；可按 runtime.integrity.block_startup_on_failure 阻断；
    # 桌面分发与安全加固 P0：security.integrity_selfcheck.enforce=true 时验签/哈希失败抛 RuntimeError 拒绝启动
    from .config import get_config

    _enforce = getattr(get_config().pydantic_config.security.integrity_selfcheck, "enforce", False)
    try:
        from .security.integrity_selfcheck import run_startup_selfcheck

        selfcheck = run_startup_selfcheck(enforce=_enforce)
        if selfcheck["failed"] > 0:
            logger.error(
                "=" * 60 + "\n"
                "[SECURITY] ⚠️  启动时核心模块完整性自检失败！\n"
                f"    失败文件: {', '.join(selfcheck['failed_files'])}\n"
                "    请检查代码是否被篡改或重新生成清单。\n" + "=" * 60
            )
        elif not selfcheck.get("manifest_signed", False):
            logger.warning("[SECURITY] 完整性清单未签名（enforce 未开启时仅告警）")
    except RuntimeError:
        # enforce 模式：验签/哈希失败 → 拒绝启动（fail-fast），不得吞掉
        raise
    except Exception as e:
        logger.debug(f"核心模块完整性自检跳过: {e}")
        selfcheck = {"failed": 0, "failed_files": []}

    # M1 整改：按配置可在自检失败时阻断启动（默认关闭）
    if selfcheck["failed"] > 0 and get_config().pydantic_config.runtime.integrity.block_startup_on_failure:
        raise RuntimeError(
            f"核心模块完整性自检失败 ({selfcheck['failed']} 项)，"
            "按 runtime.integrity.block_startup_on_failure 配置阻断启动"
        )

    # C1 整改：模型权重哈希校验（加载链路，默认关闭；清单缺失时不阻塞）
    try:
        from .model_manager import verify_model_integrity

        mi = verify_model_integrity()
        if mi.get("enabled"):
            if mi.get("mismatched") or mi.get("missing"):
                logger.warning(
                    "[SECURITY] 模型权重哈希校验：不匹配 %s，缺失 %s",
                    mi.get("mismatched"),
                    mi.get("missing"),
                )
                if get_config().pydantic_config.runtime.integrity.block_on_model_mismatch:
                    raise RuntimeError(
                        f"模型权重哈希校验失败（不匹配 {mi.get('mismatched')}），"
                        "按 runtime.integrity.block_on_model_mismatch 配置阻断启动"
                    )
            else:
                logger.info("[SECURITY] 模型权重哈希校验通过（已检 %d 项）", mi.get("checked", 0))
    except RuntimeError:
        raise
    except Exception as e:
        logger.debug(f"模型权重哈希校验跳过: {e}")

    # 数据治理评估（v2.2.1）修正：PII 留存清理已统一到 get_history_db() 单例创建时
    # 执行（purge_expired，删 DB+音频），此处不再重复调用，避免双清理路径冲突。
    # 留存口径：security.pii_retention_days 优先，回退 history.keep_days，0=永久保留。

    try:
        from .history_db import get_history_db

        history_manager = get_history_db()
        await run_in_threadpool(history_manager.sync_from_filesystem)
        logger.info("[lifespan] 历史记录全量同步完成")
        # 数据治理评估（v2.2.1）：同步后扫描孤立记录，标记 file_missing=1
        # 原实现 cleanup_orphan_records 零调用 → file_missing 从未置位，100/117 路径失效不可见。
        orphan_count = await run_in_threadpool(history_manager.cleanup_orphan_records)
        if orphan_count:
            logger.warning("[lifespan] 检测到 %d 条孤立记录（音频文件缺失），已标记 file_missing=1", orphan_count)
    except Exception as e:
        logger.exception(f"[lifespan] 历史记录全量同步失败: {e}")

    try:
        from .model_registry import load_engine_specs_from_config

        load_engine_specs_from_config()
        logger.info("[lifespan] 引擎规格加载完成")
    except Exception as e:
        logger.debug(f"[lifespan] 引擎规格加载失败（使用默认值）: {e}")

    try:
        # 此前这里写的是 `from .persona_manager import get_persona_manager`
        # + `pm.warmup_cache()`，但 persona_manager 是纯函数模块、根本没有这两个
        # 名字（旧设计遗留）。真实实现在 model_manager.warmup_persona_cache。
        # 后果：启动预热从未执行过，而失败只记 debug 日志、完全不可见。
        from .model_manager import warmup_persona_cache

        status = await run_in_threadpool(warmup_persona_cache)
        logger.info(f"[lifespan] Persona 缓存预热完成: {status}")
    except Exception as e:
        # 用 warning 而非 debug：预热失败意味着启动路径有问题（例如又出现幻影引用），
        # 埋在 debug 级别会让它在生产环境永久不可见。
        logger.warning(f"[lifespan] Persona 缓存预热跳过: {e}")

    try:
        from .monitor import get_health_monitor

        hm = get_health_monitor()
        hm.load_persisted_state()
        hm.start_background(delay_seconds=30)
        logger.info("[lifespan] HealthMonitor 后台线程已启动")
    except Exception as e:
        logger.debug(f"[lifespan] HealthMonitor 启动跳过: {e}")

    # SRE P2-3：容量采样后台任务（持续采集 GPU/CPU，供 /api/system/capacity 与告警使用）
    _capacity_stop = asyncio.Event()
    try:
        from .observability.capacity_sampler import capacity_sampling_loop

        _cap_cfg = get_config().observability_dict.get("capacity_sampling", {}) or {}
        _cap_interval = float(_cap_cfg.get("interval_seconds", 30)) if _cap_cfg.get("enabled", True) else 0.0
        if _cap_interval <= 0:
            raise RuntimeError("capacity_sampling 已禁用")
        _capacity_task = asyncio.create_task(capacity_sampling_loop(interval=_cap_interval, stop_event=_capacity_stop))
        logger.info("[lifespan] 容量采样后台任务已启动")
    except Exception as e:
        logger.debug(f"[lifespan] 容量采样任务启动跳过: {e}")
        _capacity_task = None

    # SRE P0-2：告警规则周期评估（将指标阈值事件转为告警通道通知）
    _alert_stop = asyncio.Event()
    try:
        from .observability.alerting import evaluate_rules, get_alert_manager

        async def _alert_eval_loop() -> None:
            from .config import get_config
            from .observability.metrics import collect_metrics

            while not _alert_stop.is_set():
                try:
                    metrics = collect_metrics()
                    cfg = get_config().observability_dict
                    alerts = evaluate_rules(metrics, cfg.get("alerting", {}))
                    am = get_alert_manager()
                    for a in alerts:
                        am.emit(a)
                    # 同步既有 HTTP 层仪表（prometheus_client 安装时才生效）
                    from . import metrics as _m

                    if _m.ENABLED:
                        from .model_registry import registry

                        _m.set_models_ok(bool(registry.is_engine_ready()))
                except Exception as exc:  # noqa: BLE001
                    logger.debug("[alert-eval] 规则评估异常（忽略）: %s", exc)
                try:
                    await asyncio.wait_for(_alert_stop.wait(), timeout=60)
                except asyncio.TimeoutError:
                    continue
                except asyncio.CancelledError:
                    break

        _alert_task = asyncio.create_task(_alert_eval_loop())
        logger.info("[lifespan] 告警规则评估后台任务已启动")
    except Exception as e:
        logger.debug(f"[lifespan] 告警规则评估任务启动跳过: {e}")
        _alert_task = None

    # P1-2: 断点续跑 — 启动时扫描未完成的 checkpoint 并尝试恢复（来源：Image_MultiModel）
    # 设计：
    #   - list_resumable() 顺带清理已完成/无效的 checkpoint 文件
    #   - 批量端点/批量脚本可通过 app.state.checkpoint_resume_handler 注册
    #     续跑处理器：callable(cp_dict) -> bool（是否成功恢复），支持同步或异步
    #   - 仅当 config.yaml runtime.task.auto_recover=true 时才真正续跑，
    #     否则只扫描记录（保持既有单任务行为不变）
    try:
        from .batch_inference import make_checkpoint_resume_handler
        from .checkpoint import TaskCheckpoint
        from .config import ROOT_DIR, get_config

        runtime_task = get_config().pydantic_config.runtime.task
        checkpoint_dir = os.path.join(ROOT_DIR, runtime_task.checkpoint_dir)
        checkpoint_mgr = TaskCheckpoint(checkpoint_dir=checkpoint_dir)
        pending = checkpoint_mgr.list_resumable()
        if pending:
            logger.info(f"[lifespan] 发现 {len(pending)} 个未完成的 checkpoint 可恢复")
            for cp in pending:
                logger.info(
                    f"  - task_id={cp.get('task_id')}, "
                    f"completed={cp.get('completed', 0)}/{cp.get('total', 0)}, "
                    f"remaining={len(cp.get('remaining', []))}, "
                    f"engine={cp.get('engine', '')}"
                )
        else:
            logger.debug("[lifespan] 无未完成的 checkpoint")
        app.state.checkpoint_mgr = checkpoint_mgr
        # 默认续跑处理器：批量端点/脚本通过 batch_inference.register_resume_inference_fn
        # 注册引擎推理函数后，auto_recover=true 时可自动续跑未完成 checkpoint。
        app.state.checkpoint_resume_handler = make_checkpoint_resume_handler(checkpoint_mgr)

        if runtime_task.auto_recover:
            handler = getattr(app.state, "checkpoint_resume_handler", None)
            if handler is None:
                logger.warning(
                    "[lifespan] auto_recover 已开启但未注册续跑处理器"
                    "（checkpoint_resume_handler），未完成任务将保留 checkpoint 待恢复"
                )
            else:
                resumed = 0
                for cp in pending:
                    try:
                        result = handler(cp)
                        if asyncio.iscoroutine(result):
                            result = await result
                        if result:
                            resumed += 1
                    except Exception as resume_err:
                        logger.warning(
                            "[lifespan] 恢复 checkpoint %s 失败: %s",
                            cp.get("task_id"),
                            resume_err,
                        )
                if resumed:
                    logger.info(f"[lifespan] 已从 checkpoint 恢复 {resumed} 个未完成任务")
    except Exception as e:
        logger.debug(f"[lifespan] Checkpoint 扫描跳过: {e}")

    auto_load = os.environ.get("TTS_AUTO_LOAD_MODEL", "0") == "1"
    if auto_load and not getattr(app.state, "runtime_has_torch", True):
        # 引导态（瘦包无 torch）下强制自动加载只会刷一屏 ImportError，用户还得手动去
        # 下载页装环境——这里直接跳过，把「为什么没加载」说清楚。
        logger.warning("[lifespan] 引导态（无 torch）跳过自动加载模型，请先在下载管理页安装运行环境")
        auto_load = False
    if auto_load:
        auto_engine = os.environ.get("TTS_AUTO_LOAD_ENGINE", "voxcpm2")
        app.state.model_loading = True
        app.state.model_load_progress = "正在初始化..."

        def _load_in_background() -> None:
            from .middleware.request_id import set_request_id

            set_request_id(f"bg-{threading.current_thread().name}")

            async def _update_state(**kwargs: Any) -> None:
                for k, v in kwargs.items():
                    setattr(app.state, k, v)

            def _schedule_state_update(**kwargs: Any) -> None:
                loop = _event_loop
                if loop is not None and not loop.is_closed():
                    asyncio.run_coroutine_threadsafe(_update_state(**kwargs), loop)
                else:
                    for k, v in kwargs.items():
                        setattr(app.state, k, v)

            try:
                if auto_engine == EngineName.INDEXTTS2.value:
                    from .model_manager import load_indextts2

                    logger.info("[lifespan] 后台加载 IndexTTS 2.5 模型中...")
                    gen = load_indextts2()
                else:
                    from .model_manager import load_voxcpm2

                    logger.info("[lifespan] 后台加载 VoxCPM2 模型中...")
                    gen = load_voxcpm2()
                last_status = ""
                for status_text, _, _, _ in gen:
                    last_status = status_text
                    _schedule_state_update(model_load_progress=status_text)
                    logger.info(f"[lifespan] {status_text}")
                if "失败" in last_status or "error" in last_status.lower():
                    _schedule_state_update(
                        models_ok=False,
                        model_loading=False,
                        model_load_progress=last_status,
                    )
                    logger.error(f"[lifespan] {auto_engine} 加载失败: {last_status}")
                else:
                    _schedule_state_update(
                        models_ok=True,
                        model_loading=False,
                        model_load_progress="模型已就绪",
                    )
                    logger.info(f"[lifespan] {auto_engine} 模型已就绪，服务完全启动")
            except Exception:
                # Why try/except Exception + logger.exception 不抛出:
                # 模型加载失败（OOM / 文件损坏 / 权限不足）不应阻止整个应用启动，
                # 用户可以进入 Settings 页面手动重新加载模型。
                logger.exception(f"[lifespan] {auto_engine} 模型后台加载异常")
                _schedule_state_update(
                    models_ok=False,
                    model_loading=False,
                    model_load_progress="加载失败，请查看日志",
                )
                logger.info("[lifespan] 用户可通过界面手动加载模型")

        load_thread = threading.Thread(
            target=_load_in_background,
            daemon=True,
            name="model-startup-load",
        )
        load_thread.start()
        logger.info("[lifespan] 服务已启动，模型正在后台加载...")
    else:
        logger.info("[lifespan] 自动加载已禁用，请通过界面手动加载模型")

    # RB-2: 启动临时文件定期清理后台任务（每30分钟清理一次）
    _temp_cleanup_stop = asyncio.Event()

    async def _periodic_temp_cleanup() -> None:
        """定期清理过期临时文件，避免长时间运行后临时目录堆积。"""
        from .config import get_config
        from .utils import cleanup_expired_training_data, cleanup_expired_uploads, cleanup_temp_files

        while not _temp_cleanup_stop.is_set():
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(_temp_cleanup_stop.wait(), timeout=1800)  # 30分钟
            if _temp_cleanup_stop.is_set():
                break
            try:
                removed = await run_in_threadpool(cleanup_temp_files)
                if removed > 0:
                    logger.info(f"[periodic-cleanup] 定期清理完成，删除 {removed} 个过期临时文件")
                # P1-3：同步清理超期上传文件
                ttl = get_config().pydantic_config.security.upload_ttl_days
                removed_uploads = await run_in_threadpool(cleanup_expired_uploads, ttl_days=ttl)
                if removed_uploads > 0:
                    logger.info(f"[periodic-cleanup] 超期上传文件清理完成，删除 {removed_uploads} 个")
                # P2-2：同步清理超期训练会话临时产物（security.training_data_ttl_days）
                train_ttl = get_config().pydantic_config.security.training_data_ttl_days
                removed_training = await run_in_threadpool(cleanup_expired_training_data, ttl_days=train_ttl)
                if removed_training > 0:
                    logger.info(f"[periodic-cleanup] 超期训练会话临时产物清理完成，删除 {removed_training} 个")
            except Exception:
                logger.debug("[periodic-cleanup] 定期清理异常（忽略）", exc_info=True)

    _cleanup_task = asyncio.create_task(_periodic_temp_cleanup())
    logger.info("[lifespan] 临时文件定期清理任务已启动（30分钟间隔）")

    yield

    logger.info("[lifespan] Shutdown 阶段开始")

    # 停止定期清理任务
    _temp_cleanup_stop.set()
    try:
        await asyncio.wait_for(_cleanup_task, timeout=5)
    except (asyncio.TimeoutError, Exception):
        _cleanup_task.cancel()

    # SRE：停止容量采样与告警评估后台任务
    _capacity_stop.set()
    if _capacity_task is not None:
        try:
            await asyncio.wait_for(_capacity_task, timeout=5)
        except (asyncio.TimeoutError, Exception):
            _capacity_task.cancel()
    _alert_stop.set()
    if _alert_task is not None:
        try:
            await asyncio.wait_for(_alert_task, timeout=5)
        except (asyncio.TimeoutError, Exception):
            _alert_task.cancel()

    try:
        from .model_manager import unload_all_models

        logger.info("[lifespan] 正在卸载所有模型...")
        unload_all_models()
        logger.info("[lifespan] 所有模型已卸载")
    except Exception:
        logger.exception("[lifespan] 模型卸载过程出现异常")

    # SRE P2-1：关闭 DB 前先落盘累计计数器（保证跨重启连续）
    try:
        from .monitor import get_health_monitor

        get_health_monitor().save_persisted_state()
    except Exception:
        logger.debug("[lifespan] 累计计数器持久化跳过")

    try:
        from .history_db import get_history_db

        history_manager = get_history_db()
        history_manager.close_all()
        logger.info("[lifespan] 历史记录数据库连接池已关闭")
    except Exception:
        logger.exception("[lifespan] 历史记录数据库关闭异常")

    try:
        from .utils import cleanup_temp_files

        removed = cleanup_temp_files()
        logger.info(f"[lifespan] 临时文件清理完成，删除 {removed} 个文件")
    except Exception:
        logger.exception("[lifespan] 临时文件清理异常")

    # P1-3：关闭时清理超期上传参考音频（outputs/uploads/，TTL 默认 30 天）
    try:
        from .config import get_config
        from .utils import cleanup_expired_uploads

        ttl = get_config().pydantic_config.security.upload_ttl_days
        removed_uploads = cleanup_expired_uploads(ttl_days=ttl)
        if removed_uploads > 0:
            logger.info(f"[lifespan] 超期上传文件清理完成，删除 {removed_uploads} 个文件")
    except Exception as e:
        logger.debug(f"[lifespan] 超期上传文件清理跳过: {e}")

    # P2-2：关闭时清理超期训练会话临时产物（security.training_data_ttl_days）
    try:
        from .config import get_config
        from .utils import cleanup_expired_training_data

        train_ttl = get_config().pydantic_config.security.training_data_ttl_days
        removed_training = cleanup_expired_training_data(ttl_days=train_ttl)
        if removed_training > 0:
            logger.info(f"[lifespan] 超期训练会话临时产物清理完成，删除 {removed_training} 个")
    except Exception as e:
        logger.debug(f"[lifespan] 超期训练会话临时产物清理跳过: {e}")

    _set_event_loop(None)
    logger.info("[lifespan] Shutdown 阶段完成")


def _load_or_create_csrf_secret(path: str) -> str:
    """读出 CSRF HMAC 密钥；文件不存在/为空则生成并落盘。**任何失败都硬停**。

    WHY：这里原先是 `except OSError: logger.warning("回退到无签名模式")` —— 密钥文件读不出来
    （目录只读、磁盘满、权限被改）时服务照样起、照样接请求，只是 CSRF token 从此没有 HMAC 绑定，
    而日志里只留一行 warning。这等于把安全机制的失效变成可忽略的噪音，与"前置条件不满足要
    硬失败并给出可操作建议"的口径相反（同一形状的静默降级在 #132、OpenAI 口 500 上都复现过）。
    启动期失败是可接受的：它比"跑着跑着保护没了"好发现得多，也修得起。

    Args:
        path: `data/.csrf_secret` 的绝对路径。

    Returns:
        非空的 HMAC 密钥字符串。

    Raises:
        RuntimeError: 目录/文件不可读写，或读出来的内容为空 —— 消息里带可操作的排查方向。
    """
    import secrets as _secrets

    def _tighten_mode(target: str) -> None:
        """把已存在的密钥文件收紧到 0600（POSIX 语义下才有意义）。

        只在"确实带着 group/other 位"时才动手，并且**收紧失败不升级为启动失败**：
        exFAT/FAT 这类按挂载参数定权限的文件系统，chmod 可能成功但模式不变、或直接抛错。
        那种环境下拒绝启动不会让密钥更安全，只会把本机用户的 app 变成起不来 ——
        与"只读根 fs 导致密钥取不出来"那种**功能前置条件**不同，这里失败的可行动作是
        "把 data/ 挪到支持 POSIX 权限的卷"，不是"别跑了"。
        """
        if os.name != "posix":
            # Windows 的访问控制不在 st_mode 里（只能表达只读位，普通文件恒为 0o666），
            # 在这里判"带着 other 位"会每次启动误报一条永远收不掉的 warning。
            # 密钥目录在用户自己的 AppData/data 下，继承的是该用户的 ACL。
            return
        try:
            if os.stat(target).st_mode & 0o077 == 0:
                return
            os.chmod(target, 0o600)
            still = os.stat(target).st_mode & 0o077
            if still:
                logger.warning(
                    "[create_app] CSRF 密钥文件权限仍是 %o（该文件系统不支持 POSIX 权限？）。"
                    "密钥只用于本地 CSRF HMAC 绑定；如需收紧请把 data/ 放到支持权限位的卷上。",
                    0o600 | still,
                )
        except OSError as exc:
            logger.warning(
                "[create_app] 无法收紧 CSRF 密钥文件权限（%s: %s）——继续启动，"
                "但请把 data/ 目录权限作为部署项检查一次。",
                type(exc).__name__,
                exc,
            )

    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        secret = ""
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                secret = f.read().strip()
            _tighten_mode(path)
        if not secret:
            secret = _secrets.token_urlsafe(48)  # nosec B311 - 密码学安全随机源，非伪随机
            # 0o600 在建文件那一刻就生效（umask 只会往上减位，加不出 group/other 权限），
            # 不留"先按 0644 建出来、再改权限"的窗口。
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                # 文件若已存在（上一版留了个空的），open 的 mode 参数会被忽略，
                # 所以趁 O_TRUNC 之后、写密钥之前按路径再收紧一次。
                # （不用 os.fchmod：它在 Windows 上不存在，会让启动直接 AttributeError。）
                _tighten_mode(path)
                # 明文落盘是设计前提：密钥要跨进程存活，否则每次重启都把已打开的页面变成 403。
                # 风险面只剩"同机其他用户读得到"，由上面的 0600 + 权限测试收口（论证全文见 PR #109）。
                f.write(secret)  # codeql[py/clear-text-storage-sensitive-data] ignore -- 见上一行
            logger.info("[create_app] 已生成新的 CSRF HMAC 密钥: %s（权限 0600）", path)
        return secret
    except OSError as exc:
        raise RuntimeError(
            f"CSRF HMAC 密钥不可用（{type(exc).__name__}: {exc}），拒绝以「无签名模式」启动。"
            f"请检查 {path} 所在目录是否存在、可写、磁盘未满；"
            "容器/桌面部署需把 data/ 挂成可写卷（只读根 fs 时 data 走 volume，见 docker-compose.yml）。"
        ) from exc


def create_app() -> FastAPI:
    """创建并返回配置完整的 FastAPI 应用实例。

    中间件注册顺序（按 ASGI 调用栈从外到内，请求先经过先注册的）：
        1. RequestIDMiddleware：最早注入 request_id，后续所有 logger/异常处理
           都能读取到 request_id（Why：CSRF/APIAuth/error_handler 日志中都要
           带 request_id 做链路追踪，所以必须在最外层）
        2. CORSMiddleware：处理跨域预检 OPTIONS，放行后才进入业务中间件
        3. CSRFMiddleware：在 CORS 之后（Why：CORS 预检 OPTIONS 请求不携带
           CSRF Token，如果 CSRF 在 CORS 之前会拦截 OPTIONS 导致跨域失败）
        4. APIAuthMiddleware：在 CSRF 之后，对程序化 Bearer Token 调用做认证
        5. error_handler（通过 add_exception_handler 注册）：最内层捕获异常

    路由挂载：
        - ``/static``：CachedStaticFiles 静态资源（带 Cache-Control）
        - ``/api/persona``、``/api/model``、``/api/generate/*`` 等：
          通过 ``_discover_routes`` 递归发现并 include_router

    Raises:
        无：模板目录不存在时会回退到最小模板，不会抛出异常。

    Returns:
        配置完成的 FastAPI 实例。
    """
    from . import metrics as _metrics
    from .config import get_config

    app = FastAPI(
        title="TTS MultiModel Voice Studio",
        description="多模型语音合成平台，支持 VoxCPM2 和 IndexTTS2 引擎",
        version=get_config().version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    install_healthz(app, "TTS-MultiModel", str(get_config().version), model_state="see /api/health/ping")

    # --- 运行形态探测（瘦包引导态降级）---
    # 瘦包内置的引导解释器（app/bootstrap/）没有 torch，模型管理器/引擎路由全部不可用，
    # 但「下载管理」页必须活着——它是用户装环境的唯一通道。这里**不 import torch**
    # （import 一次要数秒，且会污染状态端点），只用 find_spec 判断是否已装环境。
    # 判据说明：RUNTIME.json 才是「环境装好」的权威标志，find_spec 只用于日志与降级决策。
    from importlib.util import find_spec

    has_torch = find_spec("torch") is not None
    app.state.config = get_config()
    app.state.runtime_has_torch = has_torch
    # 契约：无 torch 时显式置 None，调用方据此跳过模型相关逻辑（不靠捕获 ImportError）
    app.state.model_manager = None
    if not has_torch:
        logger.warning(
            "[create_app] 未检测到 torch：以引导态启动，模型管理与推理引擎路由将被跳过，"
            "用户需在「下载管理」页安装运行环境"
        )

    # --- 异常处理器：注册顺序不敏感，按 Exception 子类匹配 ---
    app.add_exception_handler(TTSError, tts_error_handler)
    app.add_exception_handler(ValidationError, validation_error_handler)
    # 表单/查询参数类型错（如 cfg="abc"）抛的是 RequestValidationError，它是
    # pydantic ValidationError 的**兄弟类**而非子类，上面那行不会命中 —— 缺这条
    # 注册时会退回 FastAPI 默认处理器，把 {"detail":[{"type":"float_parsing"…
    # 原样吐给 htmx 表单，被 innerHTML 直接换进结果区给用户看。
    # 注册时会报 arg-type（Starlette stub 对 exc 形参不变，上面两行同样如此）；
    # 这里显式 ignore 以免 mypy 棘轮基线被这条新增注册顶高。
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, generic_error_handler)

    # --- 中间件注册顺序 ---
    # Starlette 的 add_middleware 是 insert(0)，**后注册的在最外层**（不是先注册的最外）。
    # 所以下面按「内 → 外」的顺序注册：CORS → CSRF → APIAuth → RateLimit → 指标 →
    # GZip → SecurityHeaders → RequestID。最终请求链最外层是 RequestID，其次是
    # SecurityHeaders（这样 CSRF/APIAuth 自己产生的 401/403 也带 CSP/nosniff 头，
    # 对应安全评估 M-02），最内层才进路由。
    # 注：此前把 SecurityHeaders / RequestID 放在最前面注册，实际落到了最内层，
    # M-02 与「request_id 覆盖中间件日志」两个目标都没有真正生效。

    # CORS 在 CSRF 之前（更靠内）：CORS 预检 OPTIONS 不携带 CSRF Token，
    # 必须先由 CORSMiddleware 放行 OPTIONS，否则 CSRF 会拦截预检请求。
    cors_origins_str = os.environ.get("TTS_CORS_ORIGINS", "")
    if cors_origins_str:
        cors_origins = [o.strip() for o in cors_origins_str.split(",") if o.strip()]
    else:
        cors_origins = [
            "http://127.0.0.1",
            "http://localhost",
            "http://127.0.0.1:7869",
            "http://localhost:7869",
            # 安全评估报告 L1：已移除无效/误导性 origin ``http://0.0.0.0:7869``。
            # 0.0.0.0 不是合法浏览器来源，且 `allow_credentials=True` 下保留它
            # 会误导运维以为「监听 0.0.0.0 也能被 CORS 放行」，与「禁止 0.0.0.0
            # 监听」红线（security-assertions CI）精神冲突。
            "http://host.docker.internal:7869",
        ]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "HX-Request", "HX-Target", "HX-Trigger"],
    )

    # P2 安全修复：CSRF Cookie HMAC 签名 — 首次启动自动生成持久化密钥
    csrf_secret_path = os.path.join(_PROJECT_ROOT, "data", ".csrf_secret")
    app.add_middleware(CSRFMiddleware, secret_key=_load_or_create_csrf_secret(csrf_secret_path))

    api_auth = get_config().api_auth_dict
    app.add_middleware(
        APIAuthMiddleware,
        enabled=api_auth.get("enabled", False),
        token=api_auth.get("token", ""),
    )

    # P2 安全修复：API 速率限制 — 防止单 IP 狂发生成请求打爆 GPU（M2：配置外置 + 可信代理 XFF）
    rl_cfg = get_config().pydantic_config.rate_limit
    app.add_middleware(
        RateLimitMiddleware,
        enabled=rl_cfg.enabled,
        requests_per_minute=rl_cfg.requests_per_minute,
        burst=rl_cfg.burst,
        trusted_proxies=rl_cfg.trusted_proxies,
        clone_max_per_hour=rl_cfg.clone_max_per_hour,
    )

    # --- Prometheus 请求计数中间件（可观测性，P2-8）---
    # Why 放在最内层（最后注册）：只统计真正进入路由的请求，
    # 被外层中间件（限流/鉴权/CSRF）直接拒绝的请求不计入业务指标，避免误报。
    @app.middleware("http")
    async def _metrics_middleware(request, call_next):  # noqa: ANN001, ANN202
        if not _metrics.ENABLED:
            return await call_next(request)
        _metrics.INFLIGHT.inc()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        except Exception:
            status_code = 500
            raise
        finally:
            _metrics.INFLIGHT.dec()
            with contextlib.suppress(Exception):  # 指标错误不得影响请求
                _metrics.REQUEST_COUNT.labels(request.method, request.url.path, status_code).inc()

    # --- 静态文件挂载：/static ---
    static_dir = os.path.join(_BASE_DIR, "static")
    os.makedirs(static_dir, exist_ok=True)
    app.mount("/static", CachedStaticFiles(directory=static_dir), name="static")

    # --- 响应压缩（P0-1）---
    # 首屏 HTML/CSS/JS 合计 ~1.9 MB，之前全部原样下发（首屏实测 8.5 MB，含字体）。
    # Starlette 的 GZipMiddleware 默认跳过 text/event-stream 与 audio/*、woff2/图片，
    # 所以 SSE（/api/sse/*）与音频流不受影响，只压文本类响应。
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)

    # 安全响应头（CSP / nosniff / frame-ancestors …）默认开启，经 config.security.headers 可关闭。
    # 注册在 GZip 之后 = 包在 GZip 外面：被限流/鉴权/CSRF 提前拒绝的响应同样带安全头。
    app.add_middleware(SecurityHeadersMiddleware, config=get_config().pydantic_config)

    # RequestID 最后注册 = 最外层：后续 CSRF、APIAuth、限流、路由 handler、异常 handler
    # 里的所有 logger 都依赖 RequestIDLogFilter 读 request_id；注入晚了前面中间件的日志就断链。
    app.add_middleware(RequestIDMiddleware)

    setup_logging()

    # --- Jinja2 模板初始化，模板缺失时回退到最小模板 ---
    templates_dir = os.path.join(_BASE_DIR, "templates")
    os.makedirs(templates_dir, exist_ok=True)
    templates: Jinja2Templates | None = None
    try:
        templates = Jinja2Templates(directory=templates_dir)
        debug_mode = os.environ.get("TTS_DEBUG", "0") == "1"
        templates.env.auto_reload = debug_mode
        from .i18n import register_i18n_filters

        register_i18n_filters(templates.env)
    except Exception as e:
        logger.exception(f"[create_app] 模板环境初始化失败: {e}")
        templates = None

    if templates is None:
        try:
            from jinja2 import DictLoader, Environment

            minimal_templates = {
                "download_guide.html": """
<html><body><h1>TTS_MultiModel 下载引导</h1>
<p>缺失模型文件，请参照文档放置模型。</p></body></html>
""",
            }
            env = Environment(loader=DictLoader(minimal_templates), autoescape=True)
            templates = Jinja2Templates(env=env)
            templates.env.globals["app_version"] = "fallback"
            logger.error("[create_app] 模板目录不可用，已回退到最小内置模板")
        except Exception:
            logger.exception("[create_app] 最小模板回退也失败，应用将无模板支持")

    if templates is not None:
        app_version = getattr(app.state, "version", None) or os.environ.get("TTS_APP_VERSION")
        if not app_version:
            app_version = str(int(time.time()))
        templates.env.globals["app_version"] = app_version
        # P0-2：?v= 用「config.version + 静态资源指纹」，不再用每次启动都变的时间戳。
        try:
            from .asset_version import compute_asset_version

            templates.env.globals["asset_version"] = compute_asset_version()
        except Exception:  # noqa: BLE001
            templates.env.globals["asset_version"] = app_version
        app.state.templates = templates

    # --- 轻量级健康检查端点 ---
    @app.get("/api/health/ping")
    async def health_ping() -> dict[str, Any]:
        """Quick liveness probe -- returns 200 if the server is running.

        报告 D1：委托给 routes/system/health.ping（唯一规范实现），消除双探针
        语义分歧（此前两处返回结构不同：ts vs timestamp、有无 version）。

        Returns:
            包含 status / timestamp / version 的健康心跳响应。
        """
        from .routes.system.health import ping as system_ping

        return system_ping()

    @app.get("/api/health/ready")
    async def health_ready() -> dict[str, Any]:
        """Readiness 探针 —— 统一委托给 routes/system/health.ready（深度检查，避免双探针语义分歧）。"""
        from .routes.system.health import ready as system_ready

        return await system_ready()

    @app.get("/readyz")
    async def readyz() -> Response:
        """k8s 风格 readiness 探针：模型未加载时返回 503（真正的流量闸门）。

        Why 与 /api/health/ready 分离：后者是"深度健康报告"（degraded 仍 200，
        供 WebUI 展示告警），不能作为 k8s readinessProbe —— 否则未加载模型的
        Pod 也会被 Service 选中，生成请求全部 5xx。此处以 model_loaded 为闸门。
        """
        from .routes.system.health import ready as system_ready

        result = await system_ready()
        if not result.get("model_loaded", False):
            return JSONResponse(status_code=503, content=result)
        return result

    @app.get("/metrics")
    async def prometheus_metrics() -> Response:
        """标准 Prometheus scrape 端点（根路径，便于默认 scrape_config）。"""
        from .observability.metrics import build_metrics_text

        return Response(content=build_metrics_text(), media_type="text/plain; version=0.0.4")

    # --- 自动发现并挂载路由，单个模块失败不影响其他路由 ---
    route_modules = _discover_routes(".routes")
    # P2-1：两阶段挂载。
    # 阶段 1：全量导入所有路由模块。routes/generate 采用"共享 router"模式——
    # utils.py 定义主 router，子模块（clone/design/streaming 等）导入同一对象
    # 并在其上注册端点。必须先导入全部模块（触发所有注册），否则若先发现
    # utils.py 并立即 include，此时 router 尚为空，后续子模块注册的端点不会
    # 出现在 app 中。
    # 阶段 2：按 router 对象去重后 include。同一共享 router 被多个模块 re-export，
    # 逐个 include 会导致每条路由重复 N 次（此前 281 条 Duplicate Operation ID）。
    _seen_router_ids: set[int] = set()
    _unique_routers: list[Any] = []
    for mod_name in route_modules:
        try:
            mod = importlib.import_module(mod_name)
            if hasattr(mod, "router"):
                r = mod.router
                rid = id(r)
                if rid not in _seen_router_ids:
                    _seen_router_ids.add(rid)
                    _unique_routers.append(r)
        except Exception as e:
            logger.warning(f"[create_app] 路由模块 {mod_name} 导入失败: {e}")
            continue
    for r in _unique_routers:
        app.include_router(r)

    # OpenAI 兼容 API 路由挂载（/v1/* 端点）
    try:
        from .openai_api import openai_router

        app.include_router(openai_router.router)
        logger.info("[create_app] OpenAI 兼容 API 路由已挂载 (/v1/*)")
    except Exception as e:
        logger.warning(f"[create_app] OpenAI 兼容 API 路由挂载失败: {e}")

    try:
        from pathlib import Path

        from .family_licensing import register_license_routes

        _license_root = Path(_PROJECT_ROOT)
        register_license_routes(app, _license_root, _license_root / "data" / "licenses")
    except Exception as e:
        logger.warning(f"[create_app] 许可路由挂载失败: {e}")

    return app


def find_available_port(start_port: int, max_attempts: int = 20, host: str = "127.0.0.1") -> int:
    """从 ``start_port`` 开始递增查找一个可用端口（被占用时自动 +1）。

    用于启动脚本在默认端口被占用时自动切换到下一个可用端口，
    避免因为端口冲突而启动失败或阻塞等待人工确认。

    检测策略（双重校验，避免竞态与 ``TIME_WAIT`` 误判）：

    1. ``connect_ex`` 返回 ``0`` 表示该端口当前可连接（已被占用），跳过；
    2. 看似空闲时再实际 ``bind`` 一次，确认端口真正可用。

    Args:
        start_port: 起始端口号。
        max_attempts: 最大尝试次数（默认 20，即最多尝试到 ``start_port + 19``）。
        host: 绑定的主机地址，默认 ``127.0.0.1``。

    Returns:
        int: 找到的可用端口；若所有尝试端口都不可用则回退返回 ``start_port``。
    """
    import socket

    for attempt in range(max_attempts):
        test_port = start_port + attempt
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(1)
                if s.connect_ex((host, test_port)) == 0:
                    continue  # 端口被占用，尝试下一个
                s2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                try:
                    s2.bind((host, test_port))
                    s2.close()
                    return test_port
                except OSError:
                    s2.close()
                    continue
        except OSError:
            continue
    return start_port


def run_server(ip: str = "127.0.0.1", port: int = 7869) -> None:
    """启动 uvicorn 服务器。

    若目标端口被占用，会自动向后寻找第一个可用端口（7869 → 7870 → …），
    不会因端口冲突而阻塞或启动失败。

    Args:
        ip: 监听地址，默认 ``127.0.0.1``。
        port: 监听端口，默认 ``7869``（被占用时自动递增选择）。
    """
    from .config import check_models_available, force_load_config, get_config

    force_load_config()

    # P1 安全修复：非本地绑定且未启用 API Auth 时拒绝启动（安全网）
    # 防止用户在 0.0.0.0 等对外地址上无认证暴露所有 /api/* 接口
    _LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
    if ip not in _LOCAL_HOSTS:
        auth_cfg = get_config().api_auth_dict
        if not auth_cfg.get("enabled") or not auth_cfg.get("token"):
            logger.error(
                "[run_server] 安全网拦截：监听地址 %s 为非本地绑定，"
                "但 API 认证未启用（api_auth.enabled=false 或 token 为空）。"
                "请在 config.yaml 中设置 api_auth.enabled=true 和一个安全的 token，"
                "或仅使用 127.0.0.1 本地绑定。拒绝启动以防止未授权访问。",
                ip,
            )
            raise SystemExit(1)

    app = create_app()
    models_ok, missing = check_models_available()
    app.state.models_ok = models_ok
    app.state.missing_models = missing
    version = get_config().version
    app.state.version = version

    # 即使模型文件缺失，也正常启动应用，让用户可以通过界面加载模型
    # 前端会通过 /api/model/status 检查模型状态并显示相应提示
    if not models_ok:
        logger.warning(f"[run_server] 模型文件不完整: {missing}")
        logger.warning("[run_server] 应用正常启动，用户可通过界面加载模型")

    # P1: 启动时输出归属信息（增加品牌化剥离成本）
    logger.info(
        "[run_server] TTS_MultiModel v%s © ReSerendipity, Apache 2.0 | "
        "Official: https://github.com/ReSerendipity/TTS-MultiModel",
        version,
    )

    # H2 整改：SSL 接线 —— 与 Image_MultiModel 约定对齐：仅当 ssl.enabled=true
    # 且证书文件存在时启用 HTTPS（uvicorn ssl 上下文），否则回退 HTTP
    # 值为 uvicorn.run() 的具名 kwarg（当前只有 ssl_certfile/ssl_keyfile 两个 str）；
    # 用 Any 是为了 **解包 时不与 uvicorn 其余参数的精确类型做 dict 值级比对——
    # 收窄成 str | None 会让 mypy 把该类型套到 run() 的每个参数上（float/bool/回调等）而报假错。
    ssl_kwargs: dict[str, Any] = {}
    _ssl = get_config().pydantic_config.server.ssl
    if not _ssl.enabled:
        logger.info(
            "[run_server] 以 HTTP 模式运行（如需 HTTPS 设 server.ssl.enabled=true；对外暴露请通过反向代理终止 TLS）"
        )
    elif _ssl.certfile and _ssl.keyfile and os.path.exists(_ssl.certfile) and os.path.exists(_ssl.keyfile):
        ssl_kwargs = {"ssl_certfile": _ssl.certfile, "ssl_keyfile": _ssl.keyfile}
        logger.info("[run_server] 已启用 HTTPS (SSL): cert=%s", _ssl.certfile)
    else:
        logger.warning(
            "[run_server] ssl.enabled=true 但证书文件缺失（cert=%s, key=%s），已回退 HTTP",
            _ssl.certfile,
            _ssl.keyfile,
        )
    # P2-7：显式优雅停机宽限期（秒）。容器收到 SIGTERM 后，uvicorn 在此窗口内
    # 排空在途请求（含正在进行的 GPU 推理）再退出，避免硬切断导致推理半成品/客户端报错。
    # 与 Dockerfile 的 STOPSIGNAL SIGTERM、compose 的默认 terminationGracePeriodSeconds 配合。
    graceful_timeout = int(os.environ.get("TTS_GRACEFUL_SHUTDOWN_S", "60"))

    # 自动端口转换：若目标端口被占用，向后寻找第一个可用端口
    actual_port = find_available_port(int(port), host=ip)
    if actual_port != int(port):
        logger.warning("[run_server] 端口 %s 已被占用，自动切换到可用端口 %s", int(port), actual_port)
    else:
        logger.info("[run_server] 监听端口: %s", actual_port)

    # 将实际监听端口写入 .server_port，供启动器/探针等外部工具读取
    try:
        _sp_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".server_port")
        with open(_sp_path, "w", encoding="utf-8") as _spf:
            _spf.write(str(actual_port))
    except Exception:
        pass

    uvicorn.run(
        app,
        host=ip,
        port=actual_port,
        timeout_graceful_shutdown=graceful_timeout,
        **ssl_kwargs,
    )


if __name__ == "__main__":
    """python -m integrated_app.app_server --host 127.0.0.1 --port 7869"""
    import argparse

    parser = argparse.ArgumentParser(description="TTS MultiModel server")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    parser.add_argument("--port", type=int, default=7869, help="监听端口")
    args = parser.parse_args()
    run_server(ip=args.host, port=args.port)
