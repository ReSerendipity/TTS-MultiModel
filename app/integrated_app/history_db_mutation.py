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


class HistoryMutationMixin:
    """删除、隐藏、恢复、文件一致性清理。"""

    # 组合属性：由其他 Mixin / 最终类提供，此处仅声明类型（annotation-only，运行期无效果）
    _db_path: Any
    _execute: Any
    _recompute_chain_from: Any
    _transaction: Any
    insert_batch: Any

    def delete_record(
        self,
        record_id: int,
        delete_file: bool = True,
    ) -> tuple[bool, str]:
        """按记录 id 删除单条历史记录，可选同步删除磁盘文件。

        Args:
            record_id: 要删除的记录主键 ``id``。
            delete_file: 是否同时删除 DB 记录中的 ``filepath`` 对应磁盘文件。
                默认 True（用户从 UI 删除通常希望文件一起清理）。

        Returns:
            ``(success: bool, message: str)`` 二元组：
            - success = True：DB 记录删除成功（如果 delete_file=True 且文件
              不存在，不会导致 success=False，因为文件可能已被用户手动清理）。
            - message：人类可读的结果描述（成功时为空串或成功提示，失败时
              包含具体错误原因）。
        """
        filepath_to_delete: str | None = None
        try:
            with self._transaction() as conn:
                if delete_file:
                    cursor = conn.execute(
                        "SELECT filepath FROM generation_history WHERE id = ?",
                        (record_id,),
                    )
                    row = cursor.fetchone()
                    if row and row["filepath"]:
                        filepath_to_delete = row["filepath"]
                cursor = conn.execute(
                    "DELETE FROM generation_history WHERE id = ?",
                    (record_id,),
                )
                if cursor.rowcount == 0:
                    return (False, f"未找到 id={record_id} 的历史记录")
        except Exception as e:
            logger.error(f"[history_db] 删除记录 id={record_id} 失败: {e}", exc_info=True)
            return (False, f"DB 删除失败: {e}")

        # H-R4: 事务成功后才删文件；DB 失败不影响磁盘，保证 DB 为事实源
        if filepath_to_delete and delete_file:
            if os.path.exists(filepath_to_delete):
                try:
                    os.remove(filepath_to_delete)
                    logger.debug(f"已删除文件: {filepath_to_delete}")
                except OSError as e:
                    logger.error(f"删除文件失败 {filepath_to_delete}: {e}")
                    return (True, f"DB 记录已删除，但文件删除失败: {e}")
            else:
                # 文件不存在（可能被用户手动清理），不视为失败
                logger.info(f"[history_db] 文件已不存在，跳过删除: {filepath_to_delete}")
        # 数据治理评估（v2.2.1）：删除后重算 HMAC 链，避免后继节点 prev_hash 断链
        self._recompute_chain_from(record_id)
        return (True, "")

    def delete_multiple_records_by_ids(
        self,
        record_ids: list[int],
        delete_file: bool = True,
    ) -> tuple[int, list[str]]:
        """按记录 id 列表批量删除历史记录，可选同步删除磁盘文件。

        H-R4 "文件删除移出事务"设计：
        1. 先在 DB 事务内按 id 批量 DELETE 记录，并在同一事务中 SELECT
           收集对应 filepath（若 delete_file=True）；
        2. 事务 COMMIT 成功之后，才遍历 filepath 列表删文件；
        3. 若 DB 事务中途回滚（如磁盘满、锁超时），filepath 还没被删除，
           用户数据不会丢失。**保证 DB 永远是事实源**。

        H-R5 分块：按 _CHUNK_SIZE=500 条分块执行 IN 子句 DELETE，避免变量
        数超过 SQLITE_MAX_VARIABLE_NUMBER。

        Args:
            record_ids: 要删除的记录主键 id 列表。会自动去重。
            delete_file: 是否同步删除每条记录的 filepath 对应磁盘文件。

        Returns:
            ``(deleted_count: int, failed_files: list[str])`` 二元组：
            - deleted_count：DB 中实际删除的记录行数（受 rowcount 影响）。
            - failed_files：删除失败的磁盘文件路径列表（DB 删除成功但文件
              删除失败的那些）。空列表表示所有文件均已删除成功 / 不存在。
        """
        if not record_ids:
            return (0, [])
        unique_ids: list[int] = list(dict.fromkeys(record_ids))
        filepaths_to_delete: list[str] = []
        deleted_count = 0

        # H-R4: 事务内只做 DB 操作，收集待删文件路径
        for chunk_start in range(0, len(unique_ids), _CHUNK_SIZE):
            chunk = unique_ids[chunk_start : chunk_start + _CHUNK_SIZE]
            placeholders = ",".join("?" * len(chunk))
            with self._transaction() as conn:
                if delete_file:
                    cursor = conn.execute(
                        f"SELECT filepath FROM generation_history WHERE id IN ({placeholders})",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                        chunk,
                    )
                    for row in cursor.fetchall():
                        if row["filepath"]:
                            filepaths_to_delete.append(row["filepath"])
                cursor = conn.execute(
                    f"DELETE FROM generation_history WHERE id IN ({placeholders})",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                    chunk,
                )
                deleted_count += cursor.rowcount

        # H-R4: 事务成功后才删文件；DB 失败不会到这里
        failed_files: list[str] = []
        if filepaths_to_delete:
            for filepath in filepaths_to_delete:
                if os.path.exists(filepath):
                    try:
                        os.remove(filepath)
                        logger.debug(f"已删除文件: {filepath}")
                    except OSError as e:
                        logger.error(f"删除文件失败 {filepath}: {e}")
                        failed_files.append(filepath)
                else:
                    # 文件已被用户手动清理，不视为失败
                    logger.info(f"[history_db] 文件已不存在，跳过删除: {filepath}")
        # 数据治理评估（v2.2.1）：批量删除后重算 HMAC 链
        if deleted_count > 0 and unique_ids:
            self._recompute_chain_from(min(unique_ids))
        return (deleted_count, failed_files)

    def delete_multiple_records(
        self,
        filenames: list[str],
        delete_files: bool = False,
    ) -> int:
        """按文件名批量删除历史记录，可选同步删除磁盘文件。

        H-R4 设计：文件删除移出事务，保证数据一致性。
        1. 先在事务内删除 DB 记录并收集 filepath；
        2. 事务 COMMIT 成功后，才遍历 filepath 列表删文件；
        3. DB 事务中途回滚时文件不会被删，保证 DB 为事实源。
        H-R5：IN 子句按 _CHUNK_SIZE=500 分块，避免变量数超限。

        Args:
            filenames: 要删除的文件名列表（自动去重）。
            delete_files: 是否同时删除磁盘上的音频文件，默认 False。

        Returns:
            int: DB 中实际删除的记录行数。
        """
        if not filenames:
            return 0
        filenames = list(dict.fromkeys(filenames))
        filepaths_to_delete: list[str] = []
        count = 0
        min_deleted_id: int | None = None

        # H-R4: 事务内只做 DB 操作，收集待删文件路径
        for chunk_start in range(0, len(filenames), _CHUNK_SIZE):
            chunk = filenames[chunk_start : chunk_start + _CHUNK_SIZE]
            placeholders = ",".join("?" * len(chunk))
            with self._transaction() as conn:
                # 数据治理评估（v2.2.1）：删除前记录最小 id，用于删除后重算 HMAC 链
                min_row = conn.execute(
                    f"SELECT MIN(id) FROM generation_history WHERE filename IN ({placeholders})",
                    chunk,
                ).fetchone()
                if min_row and min_row[0] is not None and (min_deleted_id is None or min_row[0] < min_deleted_id):
                    min_deleted_id = min_row[0]
                if delete_files:
                    cursor = conn.execute(
                        f"SELECT filepath FROM generation_history WHERE filename IN ({placeholders})",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                        chunk,
                    )
                    for row in cursor.fetchall():
                        if row["filepath"]:
                            filepaths_to_delete.append(row["filepath"])
                cursor = conn.execute(
                    f"DELETE FROM generation_history WHERE filename IN ({placeholders})",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                    chunk,
                )
                count += cursor.rowcount

        # H-R4: 事务成功后才删文件；失败不影响 DB 一致性
        if filepaths_to_delete:
            for filepath in filepaths_to_delete:
                if os.path.exists(filepath):
                    try:
                        os.remove(filepath)
                        logger.debug(f"已删除文件: {filepath}")
                    except OSError as e:
                        logger.error(f"删除文件失败 {filepath}: {e}")
                else:
                    logger.info(f"[history_db] 文件已不存在，跳过删除: {filepath}")
        # 数据治理评估（v2.2.1）：删除后重算 HMAC 链
        if count > 0 and min_deleted_id is not None:
            self._recompute_chain_from(min_deleted_id)
        return count

    def hide_multiple_records(self, filenames: list[str]) -> int:
        """按文件名批量隐藏历史记录（设置 hidden=1）。

        隐藏的记录默认不在 UI 列表中显示，但仍保留在数据库中可恢复。
        H-R5：IN 子句按 _CHUNK_SIZE=500 分块。

        Args:
            filenames: 要隐藏的文件名列表（自动去重）。

        Returns:
            int: 实际被标记为隐藏的记录行数。
        """
        if not filenames:
            return 0
        filenames = list(dict.fromkeys(filenames))
        total = 0
        for chunk_start in range(0, len(filenames), _CHUNK_SIZE):
            chunk = filenames[chunk_start : chunk_start + _CHUNK_SIZE]
            placeholders = ",".join("?" * len(chunk))
            with self._transaction() as conn:
                cursor = conn.execute(
                    f"UPDATE generation_history SET hidden = 1, deleted_at = datetime('now') WHERE filename IN ({placeholders}) AND hidden = 0",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                    chunk,
                )
                total += cursor.rowcount
        return total

    def show_multiple_records(self, filenames: list[str]) -> int:
        """按文件名批量恢复显示历史记录（设置 hidden=0）。

        取消隐藏，让记录重新出现在 UI 列表中。
        H-R5：IN 子句按 _CHUNK_SIZE=500 分块。

        Args:
            filenames: 要恢复显示的文件名列表（自动去重）。

        Returns:
            int: 实际被取消隐藏的记录行数。
        """
        if not filenames:
            return 0
        filenames = list(dict.fromkeys(filenames))
        total = 0
        for chunk_start in range(0, len(filenames), _CHUNK_SIZE):
            chunk = filenames[chunk_start : chunk_start + _CHUNK_SIZE]
            placeholders = ",".join("?" * len(chunk))
            with self._transaction() as conn:
                cursor = conn.execute(
                    f"UPDATE generation_history SET hidden = 0, deleted_at = NULL WHERE filename IN ({placeholders}) AND hidden = 1",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                    chunk,
                )
                total += cursor.rowcount
        return total

    def hide_multiple_records_by_ids(self, record_ids: list[int]) -> int:
        """按记录 ID 列表批量隐藏历史记录（设置 hidden=1）。

        隐藏的记录默认不在 UI 列表中显示，但仍保留在数据库中可恢复。
        H-R5：IN 子句按 _CHUNK_SIZE=500 分块。

        Args:
            record_ids: 要隐藏的记录 ID 列表（自动去重）。

        Returns:
            int: 实际被标记为隐藏的记录行数。
        """
        if not record_ids:
            return 0
        unique_ids: list[int] = list(dict.fromkeys(record_ids))
        total = 0
        for chunk_start in range(0, len(unique_ids), _CHUNK_SIZE):
            chunk = unique_ids[chunk_start : chunk_start + _CHUNK_SIZE]
            placeholders = ",".join("?" * len(chunk))
            with self._transaction() as conn:
                cursor = conn.execute(
                    f"UPDATE generation_history SET hidden = 1, deleted_at = datetime('now') WHERE id IN ({placeholders}) AND hidden = 0",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                    chunk,
                )
                total += cursor.rowcount
        return total

    def show_multiple_records_by_ids(self, record_ids: list[int]) -> int:
        """按记录 ID 列表批量恢复显示历史记录（设置 hidden=0）。

        取消隐藏，让记录重新出现在 UI 列表中。
        H-R5：IN 子句按 _CHUNK_SIZE=500 分块。

        Args:
            record_ids: 要恢复显示的记录 ID 列表（自动去重）。

        Returns:
            int: 实际被取消隐藏的记录行数。
        """
        if not record_ids:
            return 0
        unique_ids: list[int] = list(dict.fromkeys(record_ids))
        total = 0
        for chunk_start in range(0, len(unique_ids), _CHUNK_SIZE):
            chunk = unique_ids[chunk_start : chunk_start + _CHUNK_SIZE]
            placeholders = ",".join("?" * len(chunk))
            with self._transaction() as conn:
                cursor = conn.execute(
                    f"UPDATE generation_history SET hidden = 0, deleted_at = NULL WHERE id IN ({placeholders}) AND hidden = 1",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                    chunk,
                )
                total += cursor.rowcount
        return total

    def show_all_records(self) -> int:
        """恢复显示所有已隐藏的记录（设置 hidden=0）。

        Returns:
            int: 实际被取消隐藏的记录行数。
        """
        with self._transaction() as conn:
            cursor = conn.execute("UPDATE generation_history SET hidden = 0 WHERE hidden = 1")
            return cursor.rowcount

    def list_deleted_records(self, limit: int = 50, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        """列出回收站中的记录（hidden=1），按删除时间倒序。

        回收站记录即被隐藏的历史记录；deleted_at 为 NULL 的旧记录排在末尾。
        用于 UI 回收站列表与运维清理核查。

        Returns:
            (records, total)：记录字典列表与回收站总数。
        """
        cursor = self._execute("SELECT COUNT(*) as count FROM generation_history WHERE hidden = 1")
        total = int(cursor.fetchone()["count"])
        cursor = self._execute(
            "SELECT * FROM generation_history WHERE hidden = 1 "
            "ORDER BY (CASE WHEN deleted_at IS NULL THEN 1 ELSE 0 END), deleted_at DESC "
            "LIMIT ? OFFSET ?",
            (limit, offset),
        )
        return [dict(row) for row in cursor.fetchall()], total

    def restore_records(self, record_ids: list[int]) -> int:
        """从回收站恢复记录（清除 hidden 标记与 deleted_at 时间戳）。

        Args:
            record_ids: 要恢复的记录 ID 列表（自动去重）。

        Returns:
            int: 实际被恢复的记录行数。
        """
        return self.show_multiple_records_by_ids(record_ids)

    def purge_deleted_records(self, keep_days: int = 30) -> tuple[int, list[str]]:
        """物理清理回收站中保留超过 keep_days 天的记录及其磁盘文件。

        仅清理 hidden=1 且 deleted_at 早于阈值（now - keep_days）的记录；
        deleted_at 为 NULL 的旧隐藏记录不参与自动清理（无保留期基准）。
        遵循 H-R4 设计：先收集 filepath，再删文件，最后删 DB 行，保证 DB 为事实源。

        Args:
            keep_days: 回收站保留天数，超过则物理删除，默认 30。

        Returns:
            (purged_count, failed_files)：实际删除的记录数与删除失败的磁盘文件路径。
        """
        threshold = (datetime.utcnow() - timedelta(days=keep_days)).strftime("%Y-%m-%d %H:%M:%S")
        cursor = self._execute(
            "SELECT id, filepath FROM generation_history WHERE hidden = 1 "
            "AND deleted_at IS NOT NULL AND deleted_at < ?",
            (threshold,),
        )
        rows = cursor.fetchall()
        if not rows:
            return (0, [])
        ids: list[int] = [row["id"] for row in rows]
        filepaths: list[str] = [row["filepath"] for row in rows if row["filepath"]]
        failed_files: list[str] = []
        for fp in filepaths:
            if fp and os.path.exists(fp):
                try:
                    os.remove(fp)
                except OSError as e:
                    logger.error("回收站清理删除文件失败 %s: %s", fp, e)
                    failed_files.append(fp)
        purged_count = 0
        for chunk_start in range(0, len(ids), _CHUNK_SIZE):
            chunk = ids[chunk_start : chunk_start + _CHUNK_SIZE]
            placeholders = ",".join("?" * len(chunk))
            with self._transaction() as conn:
                cursor = conn.execute(
                    f"DELETE FROM generation_history WHERE id IN ({placeholders})",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                    chunk,
                )
                purged_count += cursor.rowcount
        return (purged_count, failed_files)

    def clear_all_records(self, hide_only: bool = True) -> int:
        """清空所有历史记录。

        Args:
            hide_only: True 表示仅隐藏（设置 hidden=1，可恢复），False 表示物理删除（不可恢复）。

        Returns:
            int: 被隐藏或删除的记录数量。
        """
        if hide_only:
            with self._transaction() as conn:
                cursor = conn.execute(
                    "UPDATE generation_history SET hidden = 1, deleted_at = datetime('now') WHERE hidden = 0"
                )
                return cursor.rowcount
        else:
            with self._transaction() as conn:
                cursor = conn.execute("SELECT COUNT(*) as count FROM generation_history")
                count = cursor.fetchone()["count"]
                conn.execute("DELETE FROM generation_history")
                return count

    def get_total_count(self, include_hidden: bool = False) -> int:
        """获取历史记录总数。

        Args:
            include_hidden: 是否包含已隐藏记录，默认 False。

        Returns:
            int: 记录总数。
        """
        if include_hidden:
            cursor = self._execute("SELECT COUNT(*) as count FROM generation_history")
        else:
            cursor = self._execute("SELECT COUNT(*) as count FROM generation_history WHERE hidden = 0")
        return cursor.fetchone()["count"]

    def get_file_records_missing_on_disk(self) -> list[dict[str, Any]]:
        """查询 DB 中已标记 file_missing=1 的"文件在磁盘上不存在"记录。

        用于 UI 提示用户"以下生成记录对应的音频文件已被手动清理"，或批量
        清理这些"僵尸记录"。不做实时磁盘扫描，直接依赖
        ``cleanup_orphan_records()`` 或 ``sync_from_filesystem()`` 设置的
        ``file_missing`` 标志位，避免全表扫 + stat 调用的开销。

        Returns:
            file_missing=1 的完整记录字典列表（含 id / filename / filepath /
            created_at 等）。
        """
        cursor = self._execute(
            "SELECT * FROM generation_history WHERE file_missing = 1 ORDER BY created_timestamp DESC"
        )
        return [dict(row) for row in cursor.fetchall()]

    def cleanup_file_missing_records(
        self,
        dry_run: bool = False,
    ) -> tuple[int, int]:
        """清理 DB 中 file_missing=1 且磁盘上确实不存在的记录。

        两步一致性校验：
        1. SELECT id, filepath FROM file_missing=1 的记录；
        2. 对每条记录 **重新** ``os.path.exists(filepath)``（防止标志位陈旧，
           如用户又把文件放回了目录），只有确实不存在的才进入删除列表。

        Args:
            dry_run: True 时仅统计将被删除的数量，不实际执行 DELETE。
                用于 UI 预览"点击清理将移除 X 条记录"。

        Returns:
            ``(candidate_count: int, deleted_count: int)`` 二元组：
            - candidate_count：DB 中 file_missing=1 且磁盘上确实不存在的总数。
            - deleted_count：实际删除的行数（dry_run=True 时恒为 0）。
        """
        cursor = self._execute("SELECT id, filepath FROM generation_history WHERE file_missing = 1")
        rows = cursor.fetchall()
        to_delete_ids: list[int] = []
        for row in rows:
            fp = row["filepath"]
            if not fp or not os.path.exists(fp):
                to_delete_ids.append(row["id"])
        candidate_count = len(to_delete_ids)
        deleted_count = 0

        if not dry_run and to_delete_ids:
            # H-R5: 分块 DELETE
            for chunk_start in range(0, len(to_delete_ids), _CHUNK_SIZE):
                chunk = to_delete_ids[chunk_start : chunk_start + _CHUNK_SIZE]
                placeholders = ",".join("?" * len(chunk))
                with self._transaction() as conn:
                    cursor = conn.execute(
                        f"DELETE FROM generation_history WHERE id IN ({placeholders})",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                        chunk,
                    )
                    deleted_count += cursor.rowcount
            logger.info(f"[history_db] 清理文件缺失记录: 候选 {candidate_count} 条，实际删除 {deleted_count} 条")
            # 数据治理评估（v2.2.1）：删除后重算 HMAC 链
            if deleted_count > 0 and to_delete_ids:
                self._recompute_chain_from(min(to_delete_ids))
        return (candidate_count, deleted_count)

    def sync_from_filesystem(
        self,
        output_dir: str | None = None,
        since_mtime: float = 0.0,
    ) -> float:
        """扫描文件系统，将未入库的音频文件同步到数据库。

        仅处理 mtime > since_mtime 的文件（增量同步）。同步完成后返回并更新
        last_sync_mtime 高水位线，供下次增量同步使用。支持 .wav/.mp3/.ogg/.flac 格式。

        Args:
            output_dir: 音频输出目录，默认使用 config.SAVE_DIR。
            since_mtime: Unix 时间戳，只同步修改时间晚于此值的文件。

        Returns:
            float: 本次同步遇到的最大 mtime（新高水位线）。
        """
        import glob
        from datetime import datetime

        from .config import SAVE_DIR

        if output_dir is None:
            output_dir = SAVE_DIR

        # Get existing file paths efficiently
        existing_paths: set[str] = set()
        cursor = self._execute("SELECT filepath FROM generation_history")
        for row in cursor.fetchall():
            existing_paths.add(row["filepath"])

        audio_extensions = {".wav", ".mp3", ".ogg", ".flac"}
        records_to_insert: list[dict[str, Any]] = []
        max_mtime = since_mtime

        for ext in audio_extensions:
            pattern = os.path.join(output_dir, f"*{ext}")
            for filepath in glob.glob(pattern):
                if filepath in existing_paths:
                    continue

                try:
                    filename = os.path.basename(filepath)
                    stat = os.stat(filepath)
                    if stat.st_mtime <= since_mtime:
                        continue

                    # Extract info from filename pattern: engine_type_text_timestamp.wav
                    text_preview = filename.rsplit(".", 1)[0][:_TEXT_PREVIEW_MAX_LENGTH]

                    record: dict[str, Any] = {
                        "filename": filename,
                        "filepath": filepath,
                        "created_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                        "file_size_bytes": stat.st_size,
                        "text_preview": text_preview,
                        "engine": "unknown",
                        "output_format": ext.lstrip("."),
                        "is_success": True,
                        "is_degraded": False,
                        "tags": "",
                        "created_timestamp": stat.st_mtime,
                    }
                    records_to_insert.append(record)
                    if stat.st_mtime > max_mtime:
                        max_mtime = stat.st_mtime
                except Exception as e:
                    logger.debug(f"同步文件失败 {filepath}: {e}")

        # H-R5: insert_batch 内部已分块
        if records_to_insert:
            self.insert_batch(records_to_insert)
            logger.info(f"已从文件系统同步 {len(records_to_insert)} 个文件到历史记录数据库")

        if max_mtime > self.last_sync_mtime:
            self.last_sync_mtime = max_mtime
        return self.last_sync_mtime

    def cleanup_orphan_records(self, output_dir: str | None = None) -> int:
        """标记磁盘上对应文件已不存在的"孤立记录"为 file_missing=1。

        全表扫描所有 filepath 非空的记录，对每条执行 os.path.exists() 检查，
        不存在则标记为 file_missing=1。H-R5：UPDATE IN 子句按 _CHUNK_SIZE 分块。

        Args:
            output_dir: 输出目录（保留参数以兼容旧 API，当前未使用）。

        Returns:
            int: 被标记为 file_missing=1 的孤立记录数量。
        """
        cursor = self._execute(
            "SELECT id, filepath FROM generation_history WHERE filepath IS NOT NULL AND filepath != ''"
        )
        rows = cursor.fetchall()
        orphan_ids: list[int] = []
        for row in rows:
            if not os.path.exists(row["filepath"]):
                orphan_ids.append(row["id"])

        if orphan_ids:
            # H-R5: 分块更新
            for chunk_start in range(0, len(orphan_ids), _CHUNK_SIZE):
                chunk = orphan_ids[chunk_start : chunk_start + _CHUNK_SIZE]
                placeholders = ",".join("?" * len(chunk))
                with self._transaction() as conn:
                    conn.execute(
                        f"UPDATE generation_history SET file_missing = 1 WHERE id IN ({placeholders})",  # nosec B608: 占位符仅生成 ?，chunk 全部参数绑定
                        chunk,
                    )
            logger.info(f"已标记 {len(orphan_ids)} 条孤立记录为 file_missing")
        return len(orphan_ids)

    def estimate_size_bytes(self) -> int:
        """返回历史库文件总体积（主库 + WAL + SHM），用于磁盘容量治理。

        Returns:
            int: 字节数；文件不存在时记为 0。
        """
        total = 0
        for suffix in ("", "-wal", "-shm"):
            path = f"{self._db_path}{suffix}"
            if os.path.exists(path):
                with contextlib.suppress(OSError):
                    total += os.path.getsize(path)
        return total

    def prune_old_records(self, keep_days: int) -> int:
        """按保留天数裁剪历史记录（数据生命周期治理）。

        对应 ``config.yaml -> history.keep_days``：
        - ``0`` 或负数 → **不裁剪**（永久保留，与历史行为一致）；
        - ``>0`` → 删除 ``created_timestamp`` 早于 ``now - keep_days 天`` 的记录。

        **只删 DB 记录，不删磁盘音频文件**（音频由用户手动或 outputs 清理逻辑
        管理，避免误删仍可播放的素材）。``created_timestamp == 0`` 的极旧记录
        （早于该字段引入）被视为无有效时间，不参与裁剪，防止误删。

        Args:
            keep_days: 保留天数。

        Returns:
            int: 实际删除的记录条数。
        """
        if not keep_days or keep_days <= 0:
            return 0

        cutoff = time.time() - keep_days * 86400.0
        with self._transaction() as conn:
            # 数据治理评估（v2.2.1）：删除前记录最小 id，用于删除后重算 HMAC 链
            min_row = conn.execute(
                "SELECT MIN(id) FROM generation_history WHERE created_timestamp > 0 AND created_timestamp < ?",
                (cutoff,),
            ).fetchone()
            min_deleted_id = min_row[0] if min_row and min_row[0] is not None else None
            cursor = conn.execute(
                "DELETE FROM generation_history WHERE created_timestamp > 0 AND created_timestamp < ?",
                (cutoff,),
            )
            deleted = cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
        if deleted:
            logger.info(f"已按 keep_days={keep_days} 裁剪 {deleted} 条过期历史记录")
            # 数据治理评估（v2.2.1）：删除后重算 HMAC 链
            if min_deleted_id is not None:
                self._recompute_chain_from(min_deleted_id)
        return deleted
