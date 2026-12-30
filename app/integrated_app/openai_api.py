"""OpenAI 兼容 API 模块（第 13 章）

提供 /v1/audio/speech 端点，兼容 OpenAI SDK 格式，
允许用户使用 openai Python 库直接调用 TTS_MultiModel 服务。

核心组件:
    - OpenAICompatibleRouter: FastAPI APIRouter，实现 /v1/audio/speech 端点
    - TaskCancelManager: 生成任务取消管理器（线程安全 + asyncio 支持）
    - BatchGenerationManager: 批量生成管理器（并发控制 + 结果收集）
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
import uuid
from enum import Enum
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from .config import SAVE_DIR
from .error_surface import safe_error_message

logger = logging.getLogger("tts_multimodel")


# ---------------------------------------------------------------------------
# 请求/响应模型
# ---------------------------------------------------------------------------


class BatchSpeechRequest(BaseModel):
    """批量语音合成请求模型。

    Attributes:
        texts: 要合成的文本列表
        model: 模型名称
        voice: 音色名称或描述
        response_format: 输出音频格式
        speed: 语速倍率
    """

    texts: list[str] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="要合成的文本列表（最多 100 条）",
    )
    model: str = Field(
        default="tts-1",
        description="模型名称: tts-1 (VoxCPM2) 或 tts-1-hd (IndexTTS2)",
    )
    voice: str = Field(
        default="alloy",
        description="音色名称或声音描述",
    )
    response_format: str = Field(
        default="wav",
        description="输出音频格式: wav, mp3, opus, aac",
    )
    speed: float = Field(
        default=1.0,
        ge=0.25,
        le=4.0,
        description="语速倍率 (0.25-4.0)",
    )

    @field_validator("model")
    @classmethod
    def validate_model(cls, v: str) -> str:
        """验证并规范化模型名称。"""
        v_lower = v.strip().lower()
        if v_lower in ("tts-1", "tts-1-hd"):
            return v_lower
        raise ValueError(f"未知模型 '{v}'，可选: tts-1, tts-1-hd")


class SpeechRequest(BaseModel):
    """OpenAI /v1/audio/speech 请求模型。

    兼容 OpenAI SDK 的 audio.speech.create() 调用格式。

    Attributes:
        model: 模型名称，映射到内部引擎
        input: 要合成的文本内容
        voice: 音色名称或描述
        response_format: 输出音频格式
        speed: 语速倍率
    """

    model: str = Field(
        default="tts-1",
        description="模型名称: tts-1 (VoxCPM2) 或 tts-1-hd (IndexTTS2)",
    )
    input: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="要合成的文本内容",
    )
    voice: str = Field(
        default="alloy",
        description="音色名称或声音描述",
    )
    response_format: str = Field(
        default="wav",
        description="输出音频格式: wav, mp3, opus, aac",
    )
    speed: float = Field(
        default=1.0,
        ge=0.25,
        le=4.0,
        description="语速倍率 (0.25-4.0)",
    )
    stream: bool = Field(
        default=False,
        description="是否以流式（chunked transfer）返回音频；false 时返回完整二进制带 Content-Length",
    )

    @field_validator("response_format")
    @classmethod
    def validate_format(cls, v: str) -> str:
        """验证音频格式是否支持。"""
        supported = {"wav", "mp3", "opus", "aac"}
        v_lower = v.strip().lower()
        if v_lower not in supported:
            raise ValueError(f"不支持的音频格式 '{v}'，可选: {', '.join(sorted(supported))}")
        return v_lower

    @field_validator("model")
    @classmethod
    def validate_model(cls, v: str) -> str:
        """验证并规范化模型名称。"""
        v_lower = v.strip().lower()
        if v_lower in ("tts-1", "tts-1-hd"):
            return v_lower
        raise ValueError(f"未知模型 '{v}'，可选: tts-1, tts-1-hd")


# ---------------------------------------------------------------------------
# 引擎映射
# ---------------------------------------------------------------------------

# OpenAI 模型名 -> 内部引擎名
_MODEL_ENGINE_MAP: dict[str, str] = {
    "tts-1": "voxcpm2",
    "tts-1-hd": "indextts2",
}

# OpenAI 预设音色名 -> 内部 persona 名（或空字符串表示使用默认）
_VOICE_PERSONA_MAP: dict[str, str] = {
    "alloy": "",
    "echo": "",
    "fable": "",
    "onyx": "",
    "nova": "",
    "shimmer": "",
}


# ---------------------------------------------------------------------------
# 音色存在性判定
# ---------------------------------------------------------------------------


def _persona_wav_exists(name: str) -> bool:
    """`name` 对应的音色 wav 是否真的在 PERSONA_DIR 之内。

    旧写法是 `os.path.exists(os.path.join(PERSONA_DIR, f"{voice}.wav"))`，把请求体里的
    `voice` 原样拼进路径：`../../..` 形式可以拿这条端点当**文件存在性探针**
    （存在则继续合成、不存在才 400，响应差异即信息）。
    这里只做目录归属判定，不做字符白名单——后者会误伤早期登记、名字里带空格或
    全角字符的音色；遍历由 containment 挡住即可。
    """
    from .persona_manager import PERSONA_DIR

    root = os.path.realpath(PERSONA_DIR)
    candidate = os.path.realpath(os.path.join(root, f"{name}.wav"))
    return candidate.startswith(root + os.sep) and os.path.isfile(candidate)


# ---------------------------------------------------------------------------
# 音频格式转换辅助
# ---------------------------------------------------------------------------


def _convert_audio_format(
    wav_path: str,
    target_format: str,
) -> str:
    """将 WAV 文件转换为目标格式。

    Args:
        wav_path: 源 WAV 文件路径
        target_format: 目标格式 (wav/mp3/opus/aac)

    Returns:
        str: 转换后的文件路径（WAV 直接返回原路径）
    """
    if target_format == "wav":
        return wav_path

    try:
        from pydub import AudioSegment
    except ImportError:
        logger.warning("[OpenAI API] pydub 未安装，无法转换格式，返回原始 WAV")
        return wav_path

    try:
        audio = AudioSegment.from_wav(wav_path)
        output_dir = os.path.dirname(wav_path)
        base_name = os.path.splitext(os.path.basename(wav_path))[0]
        output_path = os.path.join(output_dir, f"{base_name}.{target_format}")

        format_kwargs: dict[str, Any] = {"format": target_format}
        if target_format == "mp3":
            format_kwargs["bitrate"] = "192k"

        audio.export(output_path, **format_kwargs)
        return output_path
    except Exception as e:
        logger.error(f"[OpenAI API] 音频格式转换失败: {e}")
        return wav_path


def _stream_file(filepath: str, chunk_size: int = 8192):
    """生成器：逐块读取文件用于流式响应。

    Args:
        filepath: 文件路径
        chunk_size: 每块字节数

    Yields:
        bytes: 文件数据块
    """
    with open(filepath, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            yield chunk


# ---------------------------------------------------------------------------
# TaskCancelManager: 生成任务取消管理器
# ---------------------------------------------------------------------------


class TaskCancelManager:
    """生成任务取消管理器。

    跟踪活跃的生成任务，支持通过 task_id 取消任务。
    线程安全，同时支持 asyncio 事件循环中的取消操作。

    使用方式:
        manager = TaskCancelManager()

        # 注册任务
        task_id = manager.register()

        # 在生成循环中检查取消状态
        if manager.is_cancelled(task_id):
            break

        # 取消任务
        manager.cancel_task(task_id)

        # 任务完成后注销
        manager.unregister(task_id)
    """

    def __init__(self) -> None:
        self._active_tasks: dict[str, asyncio.Event] = {}
        self._cancelled_tasks: set[str] = set()
        self._lock = threading.RLock()

    def register(self, task_id: str | None = None) -> str:
        """注册一个新的生成任务。

        Args:
            task_id: 可选的任务 ID，不提供时自动生成 UUID

        Returns:
            str: 任务 ID
        """
        if task_id is None:
            task_id = str(uuid.uuid4())

        cancel_event = asyncio.Event()

        with self._lock:
            self._active_tasks[task_id] = cancel_event

        logger.debug(f"[TaskCancelManager] 注册任务: {task_id}")
        return task_id

    def unregister(self, task_id: str) -> bool:
        """注销一个生成任务。

        Args:
            task_id: 任务 ID

        Returns:
            bool: 是否成功注销
        """
        with self._lock:
            removed = self._active_tasks.pop(task_id, None) is not None
            self._cancelled_tasks.discard(task_id)

        if removed:
            logger.debug(f"[TaskCancelManager] 注销任务: {task_id}")
        return removed

    def cancel_task(self, task_id: str) -> bool:
        """取消一个活跃的生成任务。

        Args:
            task_id: 任务 ID

        Returns:
            bool: 是否成功取消（任务存在且未被取消时返回 True）
        """
        with self._lock:
            if task_id not in self._active_tasks:
                return False
            self._cancelled_tasks.add(task_id)
            cancel_event = self._active_tasks[task_id]

        # 设置取消事件（线程安全：Event.set() 本身是原子的）
        cancel_event.set()
        logger.info(f"[TaskCancelManager] 取消任务: {task_id}")
        return True

    def is_cancelled(self, task_id: str) -> bool:
        """检查任务是否已被取消。

        Args:
            task_id: 任务 ID

        Returns:
            bool: 任务是否已被取消
        """
        with self._lock:
            return task_id in self._cancelled_tasks

    def get_active_count(self) -> int:
        """获取当前活跃任务数量。

        Returns:
            int: 活跃任务数量
        """
        with self._lock:
            return len(self._active_tasks)

    def get_active_task_ids(self) -> list[str]:
        """获取所有活跃任务的 ID 列表。

        Returns:
            list[str]: 任务 ID 列表
        """
        with self._lock:
            return list(self._active_tasks.keys())

    def cancel_all(self) -> int:
        """取消所有活跃任务。

        Returns:
            int: 被取消的任务数量
        """
        with self._lock:
            task_ids = list(self._active_tasks.keys())
            for tid in task_ids:
                self._cancelled_tasks.add(tid)
                self._active_tasks[tid].set()

        if task_ids:
            logger.info(f"[TaskCancelManager] 批量取消 {len(task_ids)} 个任务")
        return len(task_ids)

    async def wait_for_cancel(self, task_id: str, timeout: float = 0.1) -> bool:
        """异步等待任务被取消。

        Args:
            task_id: 任务 ID
            timeout: 等待超时时间（秒）

        Returns:
            bool: 是否在超时前收到取消信号
        """
        with self._lock:
            event = self._active_tasks.get(task_id)
            if event is None:
                return True  # 任务不存在视为已取消

        try:
            await asyncio.wait_for(event.wait(), timeout=timeout)
            return True
        except TimeoutError:
            return False


# ---------------------------------------------------------------------------
# BatchGenerationManager: 批量生成管理器
# ---------------------------------------------------------------------------


class BatchStatus(str, Enum):  # noqa: UP042 - 保持 str/Enum 运行时语义，避免 StrEnum 改变序列化行为
    """批量生成任务状态。"""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"  # 部分成功部分失败
    CANCELLED = "cancelled"


#: 批量任务的终态集合：进入这些状态后不可再取消，只能清理记录。
#: 必须与 ``BatchStatus`` 保持一致 —— 曾遗漏 PARTIAL（该值在 540 行确实会被赋值），
#: 导致部分完成的批次仍可"取消"，并对一个已经结束的任务返回 status=cancelled。
#: 终态批量任务记录保留时长（秒）
_BATCH_RECORD_TTL_S: int = 3600

_TERMINAL_BATCH_STATUS: frozenset[str] = frozenset(
    {
        BatchStatus.COMPLETED.value,
        BatchStatus.FAILED.value,
        BatchStatus.PARTIAL.value,
        BatchStatus.CANCELLED.value,
    }
)


class BatchGenerationManager:
    """批量生成管理器。

    管理多文本的批量语音合成，控制并发度，收集完成结果。

    使用方式:
        manager = BatchGenerationManager(max_concurrent=2)

        # 提交批量任务
        batch_id = await manager.submit_batch(
            texts=["你好", "世界"],
            params={"model": "tts-1", "voice": "alloy"}
        )

        # 查询状态
        status = manager.get_batch_status(batch_id)

        # 获取结果
        results = manager.get_batch_results(batch_id)
    """

    def __init__(self, max_concurrent: int = 1) -> None:
        """初始化批量生成管理器。

        Args:
            max_concurrent: 最大并发任务数，默认 1（串行，与项目单 Worker 约束一致）
        """
        self._max_concurrent = max(1, min(max_concurrent, 4))
        self._semaphore = asyncio.Semaphore(self._max_concurrent)
        self._batches: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._cancel_manager = TaskCancelManager()

    async def submit_batch(
        self,
        texts: list[str],
        params: dict[str, Any],
    ) -> str:
        """提交批量生成任务。

        Args:
            texts: 要合成的文本列表
            params: 生成参数（model, voice, response_format, speed 等）

        Returns:
            str: 批量任务 ID
        """
        batch_id = str(uuid.uuid4())

        # P1-5：清理超过 TTL 的终态任务记录，避免长期运行下 _batches 无限增长
        now = time.time()
        with self._lock:
            stale_ids = [
                bid
                for bid, rec in self._batches.items()
                if rec.get("finished_at")
                and now - float(rec["finished_at"]) > _BATCH_RECORD_TTL_S
                and (rec["status"].value if isinstance(rec["status"], BatchStatus) else rec["status"])
                in _TERMINAL_BATCH_STATUS
            ]
            for bid in stale_ids:
                self._batches.pop(bid, None)

            self._batches[batch_id] = {
                "status": BatchStatus.PENDING,
                "total": len(texts),
                "completed": 0,
                "failed": 0,
                "results": [None] * len(texts),
                "params": params,
                "created_at": time.time(),
                "started_at": None,
                "finished_at": None,
            }

        # 启动后台任务
        asyncio.create_task(self._execute_batch(batch_id, texts, params))

        logger.info(
            f"[BatchGenerationManager] 提交批量任务: batch_id={batch_id}, "
            f"count={len(texts)}, max_concurrent={self._max_concurrent}"
        )
        return batch_id

    async def _execute_batch(
        self,
        batch_id: str,
        texts: list[str],
        params: dict[str, Any],
    ) -> None:
        """执行批量生成任务。

        Args:
            batch_id: 批量任务 ID
            texts: 文本列表
            params: 生成参数
        """
        with self._lock:
            batch = self._batches.get(batch_id)
            if batch is None:
                return
            batch["status"] = BatchStatus.IN_PROGRESS
            batch["started_at"] = time.time()

        # P1-5：批量与 WebUI 生成共用 per-engine 信号量，守住单 Worker 显存串行约束
        from .routes.generate.utils_core import _gen_semaphore_timeout, _get_generation_semaphore

        engine_name = _MODEL_ENGINE_MAP.get(params.get("model", "tts-1"), "voxcpm2")
        engine_sem = await _get_generation_semaphore(engine_name)

        async def _process_item(index: int, text: str) -> None:
            """处理单个生成项。"""
            async with self._semaphore:
                # 检查取消状态
                if self._cancel_manager.is_cancelled(batch_id):
                    return

                try:
                    await asyncio.wait_for(engine_sem.acquire(), timeout=_gen_semaphore_timeout())
                except TimeoutError:
                    logger.warning("[BatchGenerationManager] 项 %d 等待生成槽位超时", index)
                    with self._lock:
                        batch = self._batches.get(batch_id)
                        if batch is not None:
                            batch["failed"] += 1
                    return

                task_id = self._cancel_manager.register()
                try:
                    result = await self._generate_single(text, params)

                    with self._lock:
                        batch = self._batches.get(batch_id)
                        if batch is None:
                            return
                        if result is not None:
                            batch["results"][index] = result
                            batch["completed"] += 1
                        else:
                            batch["failed"] += 1
                except Exception as e:
                    logger.error(f"[BatchGenerationManager] 项 {index} 生成失败: {e}")
                    with self._lock:
                        batch = self._batches.get(batch_id)
                        if batch is not None:
                            batch["failed"] += 1
                finally:
                    self._cancel_manager.unregister(task_id)
                    engine_sem.release()

        # 并发执行所有项
        tasks = [_process_item(i, text) for i, text in enumerate(texts)]
        await asyncio.gather(*tasks, return_exceptions=True)

        # 更新最终状态
        with self._lock:
            batch = self._batches.get(batch_id)
            if batch is None:
                return

            if self._cancel_manager.is_cancelled(batch_id):
                batch["status"] = BatchStatus.CANCELLED
            elif batch["failed"] == 0:
                batch["status"] = BatchStatus.COMPLETED
            elif batch["completed"] == 0:
                batch["status"] = BatchStatus.FAILED
            else:
                batch["status"] = BatchStatus.PARTIAL

            batch["finished_at"] = time.time()

        logger.info(
            f"[BatchGenerationManager] 批量任务完成: batch_id={batch_id}, "
            f"status={self._batches[batch_id]['status'].value}"
        )

    async def _generate_single(
        self,
        text: str,
        params: dict[str, Any],
    ) -> str | None:
        """执行单个文本的语音合成。

        Args:
            text: 要合成的文本
            params: 生成参数

        Returns:
            str | None: 生成的音频文件路径，失败返回 None
        """
        from .model_registry import registry

        engine_name = _MODEL_ENGINE_MAP.get(params.get("model", "tts-1"), "voxcpm2")
        engine = registry.get_current_engine()

        if engine is None:
            logger.error("[BatchGenerationManager] 引擎未加载")
            return None

        try:
            loop = asyncio.get_running_loop()

            if engine_name == "indextts2" and registry.current_engine == "indextts2":
                # IndexTTS2 引擎
                infer_kwargs: dict[str, Any] = {
                    "text": text,
                    # P0-1：OpenAI 兼容端点不提供任意参考音频通道；
                    # 原 params.get("ref_audio_path") 为不可达死代码，移除以防回归。
                    "spk_audio_prompt": "",
                }
                voice = params.get("voice", "")
                if voice and voice not in _VOICE_PERSONA_MAP:
                    infer_kwargs["emo_text"] = voice
                    infer_kwargs["use_emo_text"] = True

                speed = params.get("speed", 1.0)
                if speed != 1.0:
                    infer_kwargs["target_duration"] = None

                seg_result = await loop.run_in_executor(
                    None,
                    lambda: engine.infer(**infer_kwargs),
                )
                # engine.infer 对外契约是 (sample_rate, wav, output_path)，批量任务只需路径
                result_path = seg_result[2] if isinstance(seg_result, tuple) and len(seg_result) >= 3 else seg_result
            else:
                # VoxCPM2 引擎
                voice = params.get("voice", "")
                instruction = ""
                if voice and voice not in _VOICE_PERSONA_MAP:
                    instruction = voice

                result_path, _ = await loop.run_in_executor(
                    None,
                    lambda: engine.generate_voice_clone(
                        text=text,
                        instruction=instruction,
                        normalize=True,
                    ),
                )

            return result_path
        except Exception as e:
            logger.error(f"[BatchGenerationManager] 单项生成异常: {e}")
            return None

    def get_batch_status(self, batch_id: str) -> dict[str, Any] | None:
        """获取批量任务状态。

        Args:
            batch_id: 批量任务 ID

        Returns:
            dict[str, Any] | None: 状态信息，任务不存在返回 None
        """
        with self._lock:
            batch = self._batches.get(batch_id)
            if batch is None:
                return None
            return {
                "batch_id": batch_id,
                "status": batch["status"].value if isinstance(batch["status"], BatchStatus) else batch["status"],
                "total": batch["total"],
                "completed": batch["completed"],
                "failed": batch["failed"],
                "created_at": batch["created_at"],
                "started_at": batch["started_at"],
                "finished_at": batch["finished_at"],
            }

    def get_batch_results(self, batch_id: str) -> list[dict[str, Any]] | None:
        """获取批量任务结果。

        Args:
            batch_id: 批量任务 ID

        Returns:
            list[dict[str, Any]] | None: 结果列表，每项包含 index, path, status
        """
        with self._lock:
            batch = self._batches.get(batch_id)
            if batch is None:
                return None

            results = []
            for i, r in enumerate(batch["results"]):
                results.append(
                    {
                        "index": i,
                        "path": r,
                        "status": "success" if r is not None else "failed",
                    }
                )
            return results

    def cancel_batch(self, batch_id: str) -> bool:
        """取消批量任务。

        Args:
            batch_id: 批量任务 ID

        Returns:
            bool: 是否成功发起取消
        """
        with self._lock:
            batch = self._batches.get(batch_id)
            if batch is None:
                return False
            # batch["status"] 存的是 BatchStatus 成员；Python 3.11+ 下
            # str(BatchStatus.COMPLETED) 得到 "BatchStatus.COMPLETED" 而非 "completed"，
            # 因此必须显式取 .value 再与字符串集合比对。
            _status_val: str = str(getattr(batch["status"], "value", batch["status"]))
            if _status_val in _TERMINAL_BATCH_STATUS:
                return False

        return self._cancel_manager.cancel_task(batch_id)

    def cleanup_batch(self, batch_id: str) -> bool:
        """清理批量任务数据。

        Args:
            batch_id: 批量任务 ID

        Returns:
            bool: 是否成功清理
        """
        with self._lock:
            removed = self._batches.pop(batch_id, None) is not None

        if removed:
            self._cancel_manager.unregister(batch_id)
            logger.debug(f"[BatchGenerationManager] 清理批量任务: {batch_id}")
        return removed

    def list_batches(self) -> list[dict[str, Any]]:
        """列出所有批量任务的状态。

        Returns:
            list[dict[str, Any]]: 批量任务状态列表
        """
        with self._lock:
            return [self.get_batch_status(bid) for bid in self._batches]


# ---------------------------------------------------------------------------
# OpenAICompatibleRouter: FastAPI APIRouter
# ---------------------------------------------------------------------------


def _ensure_batch_content_safe(texts: list[str]) -> None:
    """P0-4：批量合成逐条执行内容安全检测，异常时 fail-closed 阻断整批。

    与 /audio/speech 单条端点使用同一 ``get_safety_detector()`` 与审计通道，
    避免批量接口成为内容安全网关的绕过口。
    """
    try:
        from .config import get_config

        if not get_config().pydantic_config.security.content_safety_enabled:
            return
        from .security.audit import log_audit
        from .security.content_safety import get_safety_detector

        detector = get_safety_detector()
        for idx, text in enumerate(texts):
            result = detector.detect(text)
            if not result.is_safe:
                log_audit(
                    "content_blocked",
                    actor="openai_client",
                    detail=f"batch[{idx}] category={result.category.value}",
                    outcome="blocked",
                )
                raise HTTPException(
                    status_code=400,
                    detail=f"内容安全检测未通过（第 {idx + 1} 条）：{result.message}",
                )
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        logger.warning(
            "[content_safety] OpenAI 批量端点内容安全检测异常，fail-closed 阻断请求: %s: %s",
            type(e).__name__,
            e,
        )
        raise HTTPException(
            status_code=500,
            detail="内容安全检测服务暂时不可用，请求已被安全策略阻断（fail-closed）。",
        ) from e


class OpenAICompatibleRouter:
    """OpenAI 兼容 API 路由器。

    创建 FastAPI APIRouter，实现 /v1/audio/speech 端点，
    接受 OpenAI SDK 格式请求，内部映射到 TTS_MultiModel 引擎。

    模型映射:
        - tts-1 -> voxcpm2
        - tts-1-hd -> indextts2

    音色映射:
        - alloy/echo/fable/onyx/nova/shimmer -> 使用默认音色
        - 其他字符串 -> 作为声音描述或 persona 名称
    """

    def __init__(self) -> None:
        self._router = APIRouter(prefix="/v1", tags=["OpenAI Compatible"])
        self._cancel_manager = TaskCancelManager()
        self._batch_manager = BatchGenerationManager(max_concurrent=1)
        self._setup_routes()

    @property
    def router(self) -> APIRouter:
        """获取 FastAPI APIRouter 实例。"""
        return self._router

    @property
    def cancel_manager(self) -> TaskCancelManager:
        """获取任务取消管理器。"""
        return self._cancel_manager

    @property
    def batch_manager(self) -> BatchGenerationManager:
        """获取批量生成管理器。"""
        return self._batch_manager

    def _setup_routes(self) -> None:
        """注册所有路由。"""

        @self._router.post(
            "/audio/speech",
            summary="语音合成（OpenAI 兼容）",
            description="兼容 OpenAI /v1/audio/speech 端点格式",
        )
        async def create_speech(request: Request, body: SpeechRequest):
            """处理 /v1/audio/speech 请求。

            Args:
                request: FastAPI 请求对象
                body: 语音合成请求体

            Returns:
                StreamingResponse: 音频流式响应
            """
            from .model_registry import registry

            # P0-1 声音克隆授权 v1 补口（OpenAI 兼容端点）：
            # 1) 拒绝携带参考音频/路径参数的请求——本端点只提供预设音色与已声明音色，
            #    不提供「任意本地音频克隆」通道（防 API 绕过 UI 授权门禁）。
            # 2) voxcpm2 引擎下 voice 传入非预设名时，必须是已登记且完成授权声明的
            #    音色（granted/self；OpenAI 端点无勾选交互，unverified 一律拒绝）。
            try:
                raw_keys = set((await request.json()).keys())
            except Exception:  # noqa: BLE001 - 非 JSON 体交给后续模型解析报错
                raw_keys = set()
            _forbidden = {"ref_audio_path", "spk_audio_prompt", "reference_audio", "ref_audio"}
            if raw_keys & _forbidden:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "OpenAI 兼容端点不支持参考音频参数（ref_audio_path 等）。"
                        "如需克隆指定音色，请先在 Web UI 登记音色并完成授权声明，再用 voice 传入音色名。"
                    ),
                )

            engine_name = _MODEL_ENGINE_MAP.get(body.model, "voxcpm2")
            if engine_name == "voxcpm2" and body.voice and body.voice not in _VOICE_PERSONA_MAP:
                from .persona_manager import get_persona_consent_state

                if not _persona_wav_exists(body.voice):
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"未知音色 '{body.voice}'。可选预设音色：{sorted(_VOICE_PERSONA_MAP)}；"
                            "或在 Web UI 登记音色并完成授权声明后传入音色名。"
                        ),
                    )
                _voice_state = get_persona_consent_state(body.voice)
                if _voice_state not in ("granted", "self"):
                    raise HTTPException(
                        status_code=403,
                        detail=(
                            f"音色 '{body.voice}' 缺少声音使用授权声明（{_voice_state}）。"
                            "OpenAI 兼容端点无法呈现勾选交互，请先在 Web UI 完成授权声明后重试。"
                        ),
                    )
                from .security.audit import log_audit

                log_audit(
                    "voice_clone",
                    actor="openai_client",
                    detail=f"persona={body.voice} consent_state={_voice_state} endpoint=openai_speech",
                    outcome="success",
                )

            # 检查引擎是否就绪
            if not registry.model_loaded:
                raise HTTPException(
                    status_code=503,
                    detail="模型未加载，请先加载模型",
                )

            if engine_name == "indextts2":
                # 2026-09-21 实测：本端点走 IndexTTS 时 `spk_audio_prompt` 恒为空（P0-1 刻意
                # 不给参考音频通道），而引擎**必须**有说话人参考，于是 engine.infer 抛
                # "说话人参考音频缺失" → 上层收敛成 500 "音频生成失败"。也就是说
                # `model=tts-1-hd` 从来没成功过 —— GPU 冒烟第 4 步首次真跑就撞出来了
                # （此前该作业在 CI 里从未执行，见 docs/SECURITY_DEPENDABOT_TRIAGE.md §2）。
                # 这里不擅自定"默认说话人"策略（那等于替用户选一条音色并绕过授权语义），
                # 只把这条结构性不支持从 500 改成 400，并指明可操作的出路。
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "OpenAI 兼容端点不提供说话人参考音频通道（P0-1），而 IndexTTS 2.5/2.0 "
                        "必需该参考，因此 model=tts-1-hd 在此端点不可用。请改用 "
                        "POST /api/generate/indextts2（表单带 ref_audio 与 has_consent），"
                        "或改用 model=tts-1（VoxCPM2，走 voice 预设音色或已授权的 persona 名）。"
                    ),
                )

            # 如果请求的引擎与当前引擎不同，提示切换
            if registry.current_engine != engine_name:
                raise HTTPException(
                    status_code=409,
                    detail=f"当前引擎为 {registry.current_engine}，请求需要 {engine_name}。请先切换引擎。",
                )

            engine = registry.get_current_engine()
            if engine is None:
                raise HTTPException(
                    status_code=503,
                    detail="引擎实例不可用",
                )

            # M3 内容安全网关：对输入文本做统一安全检测（与 routes/generate/* 同入口）
            try:
                from .config import get_config

                if get_config().pydantic_config.security.content_safety_enabled:
                    from .security.audit import log_audit
                    from .security.content_safety import get_safety_detector

                    _safety = get_safety_detector().detect(body.input)
                    if not _safety.is_safe:
                        log_audit(
                            "content_blocked", actor="openai_client", detail=_safety.category.value, outcome="blocked"
                        )
                        raise HTTPException(status_code=400, detail=f"内容安全检测未通过：{_safety.message}")
            except HTTPException:
                raise
            except Exception as e:  # noqa: BLE001
                # P2-1：安全网关 fail-closed — 检测器异常时阻断请求，禁止静默放行
                logger.warning(
                    "[content_safety] OpenAI 兼容端点内容安全检测异常，fail-closed 阻断请求: %s: %s",
                    type(e).__name__,
                    e,
                )
                raise HTTPException(
                    status_code=500,
                    detail="内容安全检测服务暂时不可用，请求已被安全策略阻断（fail-closed）。",
                ) from e

            # 注册任务以支持取消
            task_id = self._cancel_manager.register()

            try:
                loop = asyncio.get_running_loop()

                # 执行生成
                if engine_name == "indextts2":
                    result_path = await loop.run_in_executor(
                        None,
                        lambda: self._generate_indextts2(engine, body),
                    )
                else:
                    result_path = await loop.run_in_executor(
                        None,
                        lambda: self._generate_voxcpm2(engine, body),
                    )

                if result_path is None or not os.path.exists(result_path):
                    raise HTTPException(
                        status_code=500,
                        detail="音频生成失败",
                    )

                # 格式转换（P2-2：pydub/ffmpeg 导出卸载到线程，避免阻塞事件循环）
                final_path = await loop.run_in_executor(None, _convert_audio_format, result_path, body.response_format)

                # 确定内容类型
                content_types = {
                    "wav": "audio/wav",
                    "mp3": "audio/mpeg",
                    "opus": "audio/opus",
                    "aac": "audio/aac",
                }
                content_type = content_types.get(body.response_format, "audio/wav")
                common_headers = {
                    "Content-Disposition": f"attachment; filename=speech.{body.response_format}",
                    "X-Task-ID": task_id,
                }

                # P2-5：尊重 OpenAI 兼容的 stream 参数。
                # stream=true → StreamingResponse（chunked transfer，边生成边播放）。
                # stream=false（默认）→ Response 完整二进制 + Content-Length，
                # 兼容不支持 chunked 的客户端（此前 Pydantic 静默忽略 stream=true）。
                if body.stream:
                    return StreamingResponse(
                        _stream_file(final_path),
                        media_type=content_type,
                        headers=common_headers,
                    )
                with open(final_path, "rb") as f:
                    audio_bytes = f.read()
                common_headers["Content-Length"] = str(len(audio_bytes))
                return Response(
                    content=audio_bytes,
                    media_type=content_type,
                    headers=common_headers,
                )

            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"[OpenAI API] 生成失败: {e}", exc_info=True)
                raise HTTPException(
                    status_code=500,
                    detail=f"生成失败: {safe_error_message(e)}",
                ) from e
            finally:
                self._cancel_manager.unregister(task_id)

        @self._router.post(
            "/audio/speech/batch",
            summary="批量语音合成",
            description="提交批量语音合成任务",
        )
        async def create_speech_batch(
            request: Request,
            body: BatchSpeechRequest,
        ):
            """提交批量生成任务。"""
            # P0-1 补口：同 /audio/speech——拒绝参考音频参数；voxcpm2 非预设 voice
            # 必须是已登记且完成授权声明的音色。
            try:
                raw_keys = set((await request.json()).keys())
            except Exception:  # noqa: BLE001
                raw_keys = set()
            _forbidden = {"ref_audio_path", "spk_audio_prompt", "reference_audio", "ref_audio"}
            if raw_keys & _forbidden:
                raise HTTPException(
                    status_code=400,
                    detail="OpenAI 兼容端点不支持参考音频参数（ref_audio_path 等）。",
                )
            _engine_name = _MODEL_ENGINE_MAP.get(body.model, "voxcpm2")
            if _engine_name == "voxcpm2" and body.voice and body.voice not in _VOICE_PERSONA_MAP:
                from .persona_manager import get_persona_consent_state

                if not _persona_wav_exists(body.voice):
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"未知音色 '{body.voice}'。可选预设音色：{sorted(_VOICE_PERSONA_MAP)}；"
                            "或在 Web UI 登记音色并完成授权声明。"
                        ),
                    )
                _voice_state = get_persona_consent_state(body.voice)
                if _voice_state not in ("granted", "self"):
                    raise HTTPException(
                        status_code=403,
                        detail=(
                            f"音色 '{body.voice}' 缺少声音使用授权声明（{_voice_state}）。请先在 Web UI 完成授权声明。"
                        ),
                    )
            # P0-4：批量端点与单条 /audio/speech 共用内容安全网关，逐条检测、fail-closed
            _ensure_batch_content_safe(body.texts)

            batch_id = await self._batch_manager.submit_batch(
                texts=body.texts,
                params={
                    "model": body.model,
                    "voice": body.voice,
                    "response_format": body.response_format,
                    "speed": body.speed,
                },
            )
            return {"batch_id": batch_id, "status": "pending", "total": len(body.texts)}

        @self._router.get(
            "/audio/speech/batch/{batch_id}",
            summary="批量任务状态",
            description="查询批量语音合成任务状态",
        )
        async def get_batch_status(batch_id: str):
            """查询批量任务状态。"""
            status = self._batch_manager.get_batch_status(batch_id)
            if status is None:
                raise HTTPException(status_code=404, detail="批量任务不存在")
            return status

        @self._router.delete(
            "/audio/speech/batch/{batch_id}",
            summary="取消批量任务",
            description="取消仍在排队/执行中的批量语音合成任务。任务不存在返回 404；"
            "已进入终态返回 409（此类任务请改用 "
            "DELETE /v1/audio/speech/batch/{batch_id}/data 回收记录）。",
        )
        async def cancel_batch(batch_id: str):
            """取消批量任务（仅未进入终态的任务可取消）。"""
            status: dict[str, Any] | None = self._batch_manager.get_batch_status(batch_id)
            if status is None:
                raise HTTPException(status_code=404, detail="批量任务不存在")
            cur: str = str(getattr(status.get("status"), "value", status.get("status")))
            if cur in _TERMINAL_BATCH_STATUS:
                # 旧实现在这里也返回 404「不存在或已完成」——但紧随其后的 GET 仍能
                # 查到该任务，等于对存在的资源谎称不存在；且 404 无法与真正的
                # "任务不存在"区分，客户端只能盲目重试。
                raise HTTPException(
                    status_code=409,
                    detail=f"批量任务已处于终态（{cur}），无法取消；"
                    f"如需回收其记录，请调用 DELETE /v1/audio/speech/batch/{batch_id}/data",
                )
            if not self._batch_manager.cancel_batch(batch_id):
                # 读取与取消之间被别的请求改掉了状态
                raise HTTPException(status_code=409, detail="批量任务状态已变更，取消未生效")
            return {"batch_id": batch_id, "status": "cancelled"}

        @self._router.delete(
            "/audio/speech/batch/{batch_id}/data",
            summary="回收批量任务记录",
            description="删除批量任务的状态记录并注销其取消句柄；用于终态任务的资源回收。",
        )
        async def cleanup_batch_data(batch_id: str):
            """回收批量任务记录（``cleanup_batch`` 的 HTTP 入口）。"""
            if not self._batch_manager.cleanup_batch(batch_id):
                raise HTTPException(status_code=404, detail="批量任务不存在")
            return {"batch_id": batch_id, "status": "deleted"}

        @self._router.get(
            "/models",
            summary="可用模型列表",
            description="列出可用的 TTS 模型（OpenAI 兼容格式）",
        )
        async def list_models():
            """列出可用模型。"""
            return {
                "object": "list",
                "data": [
                    {
                        "id": "tts-1",
                        "object": "model",
                        "created": int(time.time()),
                        "owned_by": "tts-multimodel",
                        "engine": "voxcpm2",
                    },
                    {
                        "id": "tts-1-hd",
                        "object": "model",
                        "created": int(time.time()),
                        "owned_by": "tts-multimodel",
                        "engine": "indextts2",
                    },
                ],
            }

    @staticmethod
    def _generate_voxcpm2(engine: Any, body: SpeechRequest) -> str | None:
        """使用 VoxCPM2 引擎生成音频。

        Args:
            engine: VoxCPM2 引擎实例
            body: 请求体

        Returns:
            str | None: 音频文件路径
        """
        voice = body.voice
        instruction = ""
        if voice and voice not in _VOICE_PERSONA_MAP:
            instruction = voice

        try:
            result = engine.generate_voice_clone(
                text=body.input,
                instruction=instruction,
                normalize=True,
            )
            # VoxCPM2 generate_voice_clone 实际返回结构为
            #   ((sample_rate, wav_ndarray, filename), message)
            # 其中 filename 只是 basename，需与 SAVE_DIR 拼接成完整路径返回，
            # 否则上游 os.path.exists(result_path) 校验失败抛 500"音频生成失败"。
            if isinstance(result, tuple) and len(result) >= 1:
                inner = result[0]
                if isinstance(inner, tuple) and len(inner) >= 3:
                    path = inner[2]
                elif isinstance(inner, str):
                    path = inner
                else:
                    path = None
                if isinstance(path, str) and path:
                    full = path if os.path.isabs(path) else os.path.join(SAVE_DIR, path)
                    return full if os.path.exists(full) else None
                return None
            return result
        except Exception as e:
            logger.error(f"[OpenAI API] VoxCPM2 生成失败: {e}")
            return None

    @staticmethod
    def _generate_indextts2(engine: Any, body: SpeechRequest) -> str | None:
        """使用 IndexTTS2 引擎生成音频。

        Args:
            engine: IndexTTS2 引擎实例
            body: 请求体

        Returns:
            str | None: 音频文件路径
        """
        voice = body.voice
        infer_kwargs: dict[str, Any] = {
            "text": body.input,
            "spk_audio_prompt": "",
        }

        # 非预设音色 -> 作为情感描述
        if voice and voice not in _VOICE_PERSONA_MAP:
            infer_kwargs["emo_text"] = voice
            infer_kwargs["use_emo_text"] = True

        try:
            result = engine.infer(**infer_kwargs)
            # 本函数签名承诺返回 str | None，而 engine.infer 契约是
            # (sample_rate, wav, output_path)，必须取第三项再返回
            if isinstance(result, tuple) and len(result) >= 3:
                path = result[2]
                return path if isinstance(path, str) and path else None
            return result if isinstance(result, str) else None
        except Exception as e:
            logger.error(f"[OpenAI API] IndexTTS2 生成失败: {e}")
            return None


# ---------------------------------------------------------------------------
# 模块级单例
# ---------------------------------------------------------------------------

openai_router = OpenAICompatibleRouter()
"""OpenAI 兼容 API 路由器单例，供 app_server 自动发现和注册。"""
