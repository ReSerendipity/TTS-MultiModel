# SPDX-FileCopyrightText: Copyright (c) 2024-2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS-03：``history_db`` 拆分模块，仅承载 HistoryDatabase 的一组方法。"""

from __future__ import annotations

from .history_db_common import *  # noqa: F401,F403
from .history_db_common import (  # noqa: F401
    _ALLOWED_FILTER_KEYS,
    _ALLOWED_ORDER_BY,
    _CHUNK_SIZE,
    _FTS_MIN_QUERY_CHARS,
    _FTS_TABLE,
    _INSERT_FIELDS,
    _INSERT_PLACEHOLDERS,
    _INSERT_SQL,
    _PII_PREFIX,
    _PRAGMA_CONFIG,
    _SECONDS_PER_DAY,
    _SECONDS_PER_MONTH,
    _SECONDS_PER_WEEK,
    _TEXT_PREVIEW_MAX_LENGTH,
    _decrypt_pii,
    _decrypt_record,
    _encrypt_pii,
    _get_pii_cipher,
    _TimedConnection,
)


class HistoryWriteMixin:
    """记录构造、单条/批量写入。"""

    # 组合属性：由其他 Mixin / 最终类提供，此处仅声明类型（annotation-only，运行期无效果）
    _compute_and_store_hmac: Any
    _transaction: Any
    insert_batch: Any

    @staticmethod
    def _build_record_tuple(record: dict[str, Any], timestamp: float | None = None) -> tuple[Any, ...]:
        """REFACTOR: [H-R2] 统一构建 INSERT 参数元组，消除三处重复。

        字段顺序必须与 _INSERT_SQL 的占位符顺序一致。
        所有字段都提供默认值，避免 KeyError。

        Args:
            record: 包含生成记录字段的字典。缺失字段会回填合理默认值。
            timestamp: 可选，强制指定 created_timestamp。若为 None 则优先
                从 record["created_timestamp"] 取值，再否则取当前 ``time.time()``。

        Returns:
            与 _INSERT_SQL 占位符一一对应的有序元组，长度恒为 25。
        """
        if timestamp is None:
            timestamp = record.get("created_timestamp", time.time())
        # 数据治理评估（v2.2.1）：统一 created_at 与 created_timestamp 口径
        # 原实现 created_at 直接透传调用方值（可能是 ISO 格式或空格格式），
        # created_timestamp 另取 time.time()，导致 105 条记录两者不一致。
        # 现以 created_timestamp 为权威时间源，created_at 统一格式派生。
        from datetime import datetime

        created_at = record.get("created_at", "")
        if not created_at and timestamp:
            try:
                created_at = datetime.fromtimestamp(float(timestamp)).strftime("%Y-%m-%d %H:%M:%S")
            except (ValueError, OSError):
                created_at = ""
        elif created_at:
            # 统一格式：兼容 ISO(2026-05-04T19:05:01.065337) 和空格格式
            for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
                try:
                    parsed = datetime.strptime(created_at, fmt)
                    created_at = parsed.strftime("%Y-%m-%d %H:%M:%S")
                    break
                except ValueError:
                    continue
        return (
            record.get("filename", ""),
            record.get("filepath", ""),
            created_at,
            record.get("file_size_bytes", 0),
            record.get("duration_seconds"),
            _encrypt_pii(record.get("text_preview", "")),
            record.get("engine", "unknown"),
            record.get("model_type"),
            record.get("model_size"),
            record.get("lang", "zh"),
            record.get("persona_name"),
            record.get("output_format", "wav"),
            record.get("temperature", 0.9),
            record.get("seed", 42),
            record.get("speed", 1.0),
            1 if record.get("is_success", True) else 0,
            record.get("error_msg"),
            1 if record.get("is_degraded", False) else 0,
            record.get("tags", ""),
            1 if record.get("hidden", False) else 0,
            timestamp,
            record.get("rtf"),
            record.get("engine_version", ""),
            record.get("persona_version", ""),
            record.get("vram_peak_mb", 0),
        )

    def add_record(
        self,
        filename: str,
        filepath: str,
        created_at: str,
        file_size: int,
        text_preview: str = "",
        engine: str = "unknown",
        persona_name: str | None = None,
        duration_seconds: float = 0.0,
        rtf: float = 0.0,
    ) -> int:
        """添加一条新的生成历史记录（便捷方法）。

        内部调用 insert() 完成实际写入，字段由 _build_record_tuple 统一构建。

        Args:
            filename: 音频文件名（不含路径）。
            filepath: 音频文件绝对路径（UNIQUE 键，重复则覆盖）。
            created_at: 格式化创建时间字符串，如 "2024-01-01 12:00:00"。
            file_size: 文件大小（字节）。
            text_preview: 文本预览（截断到 100 字符）。
            engine: 使用的引擎名，默认 "unknown"。
            persona_name: 音色角色名，None 表示未指定音色。
            duration_seconds: 生成耗时（秒）。

        Returns:
            int: 新插入记录的 rowid（主键 id）。
        """
        # H-R2: 复用 _build_record_tuple
        record: dict[str, Any] = {
            "filename": filename,
            "filepath": filepath,
            "created_at": created_at,
            "file_size_bytes": file_size,
            "duration_seconds": duration_seconds,
            "rtf": rtf,
            "text_preview": text_preview,
            "engine": engine,
            "persona_name": persona_name,
        }
        return self.insert(record)

    def insert(self, record: dict[str, Any]) -> int:
        """插入一条生成记录（INSERT OR REPLACE 语义）。

        INSERT OR REPLACE 语义：
        通过 ``filepath`` 字段的 UNIQUE 索引键匹配。若 DB 中已存在相同
        filepath 的记录，则先 DELETE 旧记录再 INSERT 新记录——相当于覆盖
        整条元数据。适用于"用户重新生成同名音频文件"时更新错误信息、时长等。

        锁超时重试：
        捕获 ``OperationalError("database is locked")``，每次 sleep 100ms
        后重试，最多 3 次。超过阈值则抛出 ``TTSError(code="HISTORY_LOCKED")``，
        让前端给出"请稍后重试"的明确提示，而不是模糊的 500 错误。

        Args:
            record: 生成记录字典。字段参考 ``_INSERT_FIELDS``，缺失字段会
                由 ``_build_record_tuple`` 回填默认值。

        Returns:
            新插入（或 REPLACE 后新行）的 ``rowid``（即 ``id`` 主键）。

        Raises:
            TTSError: 锁等待超过 3 次重试仍失败，code = ``"HISTORY_LOCKED"``。
        """
        last_exc: sqlite3.OperationalError | None = None
        for attempt in range(3):
            try:
                with self._transaction() as conn:
                    cursor = conn.execute(_INSERT_SQL, self._build_record_tuple(record))
                    rowid = cursor.lastrowid
                    if rowid is None:
                        raise sqlite3.OperationalError("INSERT 执行后未返回 rowid，HMAC 链后续无法完成")
                    # P2: HMAC 链防篡改 — 插入后计算并存储哈希链
                    self._compute_and_store_hmac(conn, rowid, record)
                    return rowid
            except sqlite3.OperationalError as e:
                if "database is locked" in str(e):
                    last_exc = e
                    if attempt < 2:
                        time.sleep(0.1)
                        continue
                raise
        if last_exc is not None:
            raise TTSError(
                code="HISTORY_LOCKED",
                message="历史记录写入锁超时，请稍后重试",
                status_code=503,
            )
        return 0  # unreachable，安抚类型检查器

    def add_records_batch(self, records: list[dict[str, Any]]) -> int:
        """批量插入生成记录（add_records_batch 语义，insert_batch 的别名）。

        Args:
            records: 生成记录字典列表，每个 dict 字段参考 ``_INSERT_FIELDS``。

        Returns:
            实际插入 / REPLACE 的记录总数（等于 len(records)，空列表返回 0）。
        """
        return self.insert_batch(records)
