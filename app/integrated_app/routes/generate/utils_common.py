"""生成路由通用工具模块。

架构说明：
    本模块提供 generate 子路由的通用工具函数（不依赖具体引擎），
    被 VoxCPM2 / IndexTTS2 的生成路由共同调用，避免重复代码。

    主要功能分类：
    1. SSE 事件格式化与任务 ID 生成 (format_sse_event, new_task_id)
    2. 音频持久化 + 历史记录写入 (write_history_and_save_audio, save_uploaded_audio)
    3. 生成信号量与超时控制 (per-engine 并发限制 + 硬超时保护)
    4. OOM 降级重试机制 (_run_with_oom_retry)
    5. 音频后处理（响度归一化、语速调节、增强）
    6. 上传/文本输入校验
    7. 失败响应构建 (build_generation_error_response)
    8. S-R4: Legacy history.db 一次性迁移（两个 SQLite 路径合并）

注意：本模块同时暴露 `router = APIRouter(prefix="/api/generate")`，
    用于 app_server.py 顶层 pkgutil 扫描时挂载共享路由。
"""

import asyncio
import contextlib
import html
import json
import logging
import os
import random
import sqlite3
import threading
import time
import uuid
from datetime import datetime
from typing import Any
from urllib.parse import quote

import aiofiles
import numpy as np
from fastapi import APIRouter, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from ...audio_processing import enhance_audio
from ...config import MAX_UPLOAD_SIZE_BYTES, SAVE_DIR, get_config
from ...error_surface import redact_paths
from ...exceptions import (
    EngineSwitchError,
    GenerationCancelledError,
    InsufficientVRAMError,
    OOMRetryExhaustedError,
    TTSError,
)
from ...gpu_utils import free_gpu_memory, is_oom_error
from ...history_db import get_history_db
from ...middleware.request_id import get_request_id, set_request_id
from ...model_manager import _time_estimator
from ...monitor import get_health_monitor
from ...path_guard import ensure_within_dir, is_bare_filename
from ...security.audit import log_audit
from ...utils import is_upload_id, resolve_uploaded_audio_id
from ..system import increment_generation, log_operation

router = APIRouter(prefix="/api/generate", tags=["generate"])

logger = logging.getLogger("tts_multimodel")

# ---------------------------------------------------------------------------
# S-R4: 统一 history_db 单例 — 移除模块级独立实例，改用全局 get_history_db()
# 修复 P0 数据一致性 Bug：生成路由写入 outputs/history.db，但读取页面
# 查询 data/history.db，导致用户看不到刚生成的历史记录。
# ---------------------------------------------------------------------------
_generation_semaphores: dict[str, asyncio.Semaphore] = {}
_generation_semaphore_lock = asyncio.Lock()
_generation_retry_counter: dict[str, int] = {"total": 0, "oom_retries": 0}

# REFACTOR: 集中常量，消除魔法数字
_MAX_CONCURRENT_GENERATIONS: int = max(1, int(os.environ.get("TTS_MAX_CONCURRENT_GENERATIONS", "1")))
# E6-1 SECURITY/ROBUSTNESS: 信号量获取超时 (秒) — 用户排队等待上限
_SEMAPHORE_ACQUIRE_TIMEOUT_S: float = float(os.environ.get("TTS_SEMAPHORE_TIMEOUT_S", "120.0"))
# E6-1 SECURITY/ROBUSTNESS: 单次生成硬超时 (秒) — 防止超长文本耗尽信号量池
# 默认 600s (10 分钟)，可按硬件调优。生成超时后释放信号量，返回友好错误。
_GENERATION_HARD_TIMEOUT_S: float = float(os.environ.get("TTS_GENERATION_TIMEOUT_S", "600.0"))
# 对外错误消息长度上限：比 error_surface 的默认 200 宽松，留给中文校验提示可读性。
_CLIENT_MESSAGE_MAX_LENGTH: int = 500

# ---------------------------------------------------------------------------
# 生成结果缓存（BACKEND_DESIGN_ASSESSMENT §长期能力建设 T9）：相同请求短 TTL 命中，
# 经 config.yaml generation.cache_enabled 开启（默认关闭，零风险）。
# 仅缓存成功文件名（音频文件持久化于 SAVE_DIR），命中即复用既有文件、跳过 GPU 推理。
# ---------------------------------------------------------------------------
_GENERATION_CACHE: Any = None  # 惰性单例：`GenerationResultCache` 或 sentinel False
_GENERATION_CACHE_LOCK = threading.Lock()

# 幂等键缓存（同报告 §中期根治）：对携带 Idempotency-Key 的请求去重，防止客户端
# 网络重试导致重复生成。窗口 5 分钟，命中直接复用上次结果文件。
# 值 = (过期时刻, 文件名, 内容指纹)；指纹缺失（旧条目）时退化为「只认键」。
_IDEMPOTENCY_CACHE: dict[str, tuple[float, str, str | None]] = {}
_IDEMPOTENCY_LOCK = threading.Lock()
_IDEMPOTENCY_TTL_S: float = 300.0


_legacy_history_migrated: bool = False
_legacy_migration_lock = threading.Lock()

# S-R4: legacy history.db 路径（原 create_history_db(SAVE_DIR) 使用的路径）
_LEGACY_HISTORY_DB_PATH: str = os.path.join(SAVE_DIR, "history.db")

ALLOWED_AUDIO_EXTENSIONS: set = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".wma", ".aac"}
_DIALECT_NAMES: set = {"四川话", "粤语", "吴语", "东北话", "河南话", "闽南语", "湖南话", "湖北话", "客家话"}
_FRIENDLY_ERROR_PATTERNS: tuple[tuple[str, str], ...] = (
    (
        "use_qwen_emo",
        "情感文本描述功能需要启用 Qwen 情感分析模块。您可以："
        "1) 在设置中开启该模块后重新加载模型；"
        "2) 改用 8 维情感向量滑杆控制情绪；"
        "3) 上传一段带目标情感的参考音频。",
    ),
    (
        "qwen_emo",
        "情感文本描述功能需要启用 Qwen 情感分析模块。您可以："
        "1) 在设置中开启该模块后重新加载模型；"
        "2) 改用 8 维情感向量滑杆控制情绪；"
        "3) 上传一段带目标情感的参考音频。",
    ),
    (
        "out of memory",
        "显存不足，请尝试缩短文本、卸载其他模型或关闭占用 GPU 的程序后重试。",
    ),
    (
        "cuda out of memory",
        "显存不足，请尝试缩短文本、卸载其他模型或关闭占用 GPU 的程序后重试。",
    ),
    (
        "cuda error",
        "显卡运算发生错误，请重启服务或切换到其他引擎后重试。",
    ),
    (
        "未加载",
        "模型尚未加载，请先在设置页面加载模型后再生成。",
    ),
    (
        "not loaded",
        "模型尚未加载，请先在设置页面加载模型后再生成。",
    ),
    (
        "engine not ready",
        "模型尚未加载，请先在设置页面加载模型后再生成。",
    ),
)
_EMBEDDED_PLAYER_HTML = (
    '<div class="ep-player" data-embedded-player data-src="{audio_url}">'
    '<button type="button" class="ep-play" title="播放/暂停" aria-label="播放/暂停">'
    '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>'
    "</button>"
    '<div class="ep-body">'
    '<canvas class="ep-wave" height="44" aria-hidden="true"></canvas>'
    '<div class="ep-bar"><div class="ep-bar-fill"></div></div>'
    '<div class="ep-time"><span class="ep-time-cur">00:00</span><span class="ep-time-dur">00:00</span></div>'
    "</div></div>"
)
_last_oom_auto_reload_ts: float = 0.0
SUPPORTED_AUDIO_FORMATS: set = ALLOWED_AUDIO_EXTENSIONS
MAX_AUDIO_SIZE_MB: int = 50  # 最大音频文件大小（MB）
MAX_TEXT_LENGTH_DEFAULT: int = 5000  # 默认最大文本长度
