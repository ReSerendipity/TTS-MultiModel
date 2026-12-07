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


class HistoryStatsMixin:
    """完整性检查、统计与 JSON 迁移。"""

    # 组合属性：由其他 Mixin / 最终类提供，此处仅声明类型（annotation-only，运行期无效果）
    _execute: Any
    insert_batch: Any

    def validate_integrity(self) -> tuple[bool, str]:
        """执行 PRAGMA integrity_check 验证数据库完整性。

        Returns:
            tuple[bool, str]: (is_ok, message)
                - is_ok: True 表示完整性检查通过，False 表示数据库损坏。
                - message: SQLite 返回的检查结果文本，"ok" 表示正常，否则为错误描述。
        """
        try:
            cursor = self._execute("PRAGMA integrity_check")
            result = cursor.fetchone()
            message = result[0] if result else "unknown"
            is_ok = message == "ok"
            return (is_ok, message)
        except sqlite3.DatabaseError as e:
            return (False, str(e))

    def get_stats(self) -> dict[str, Any]:
        """获取历史记录聚合统计信息。

        Returns:
            dict[str, Any]: 包含以下字段的统计字典：
                - total_records (int): 总记录数
                - unique_engines (int): 不同引擎数量
                - unique_personas (int): 不同音色数量
                - avg_duration_seconds (float): 平均生成时长（秒）
                - avg_file_size_bytes (float): 平均文件大小（字节）
        """
        cursor = self._execute("""
            SELECT
                COUNT(*) as total,
                COUNT(DISTINCT engine) as engine_count,
                COUNT(DISTINCT persona_name) as persona_count,
                AVG(duration_seconds) as avg_duration,
                AVG(file_size_bytes) as avg_file_size
            FROM generation_history
        """)
        row = dict(cursor.fetchone())
        return {
            "total_records": row["total"],
            "unique_engines": row["engine_count"],
            "unique_personas": row["persona_count"],
            "avg_duration_seconds": round(row["avg_duration"] or 0, 2),
            "avg_file_size_bytes": round(row["avg_file_size"] or 0, 0),
        }

    def _migrate_from_json(self) -> None:
        """从旧版 JSON 格式历史记录（data/history_records.json）迁移数据到 SQLite。

        迁移完成后将原 JSON 文件重命名为 .migrated，避免重复迁移。
        空 JSON 文件直接重命名，不做数据迁移。
        迁移失败仅记录 error 日志，不影响数据库正常使用。
        """
        from .config import PROJECT_ROOT

        json_path = os.path.join(PROJECT_ROOT, "data", "history_records.json")
        migrated_path = json_path + ".migrated"

        if not os.path.exists(json_path):
            return

        # Skip if already migrated
        if os.path.exists(migrated_path):
            return

        try:
            with open(json_path, encoding="utf-8") as f:
                data: dict[str, Any] = json.load(f)

            if not data:
                # Empty JSON file, just rename
                os.rename(json_path, migrated_path)
                logger.info("空的 history_records.json 文件，已重命名为 .migrated")
                return

            records: list[dict[str, Any]] = []
            for filename, record_data in data.items():
                records.append(
                    {
                        "filename": record_data.get("filename", filename),
                        "filepath": record_data.get("filepath", ""),
                        "created_at": record_data.get("created_at", ""),
                        "file_size_bytes": record_data.get("file_size", 0),
                        "duration_seconds": record_data.get("duration_seconds", 0),
                        "text_preview": record_data.get("text_preview", ""),
                        "engine": record_data.get("engine", "unknown"),
                        "persona_name": record_data.get("persona_name"),
                        "hidden": record_data.get("hidden", False),
                        "created_timestamp": record_data.get("created_timestamp", 0),
                        "is_success": True,
                        "is_degraded": False,
                        "tags": "",
                    }
                )

            count = self.insert_batch(records)
            logger.info(f"已从 history_records.json 迁移 {count} 条记录到 SQLite")

            # Rename the JSON file to mark migration complete
            os.rename(json_path, migrated_path)
            logger.info(f"已将 {json_path} 重命名为 {migrated_path}")

        except Exception as e:
            logger.error(f"从 JSON 迁移失败: {e}")
