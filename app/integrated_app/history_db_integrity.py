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


class HistoryIntegrityMixin:
    """HMAC 链、KV、指标、过期清理。"""

    # 组合属性：由其他 Mixin / 最终类提供，此处仅声明类型（annotation-only，运行期无效果）
    _build_record_tuple: Any
    _execute: Any
    _transaction: Any

    @staticmethod
    def _get_hmac_secret() -> bytes:
        """P2: 获取或生成历史记录 HMAC 密钥。

        数据治理评估（v2.2.1）修正：密钥原存储在 ``data/.history_hmac_key``，
        与数据库同目录，攻击者拿到 data/ 即同时拿到密钥，链防护归零。
        现迁移到用户配置目录（与 DB 隔离）：
        - Windows: ``%APPDATA%/tts-multimodel/.history_hmac_key``
        - Linux/macOS: ``~/.config/tts-multimodel/.history_hmac_key``
        - 环境变量 ``TTS_HISTORY_HMAC_KEY`` 优先级最高
        - 旧路径 ``data/.history_hmac_key`` 存在时自动迁移到新路径

        Returns:
            HMAC 密钥字节串。
        """
        import hashlib
        import platform

        # 环境变量优先
        env_key = os.environ.get("TTS_HISTORY_HMAC_KEY", "")
        if env_key:
            return env_key.strip().encode("utf-8")

        # 新密钥路径（用户配置目录，与 DB 隔离）
        if platform.system() == "Windows":
            config_base = os.environ.get("APPDATA", os.path.expanduser("~"))
        else:
            config_base = os.path.join(os.path.expanduser("~"), ".config")
        key_dir = os.path.join(config_base, "tts-multimodel")
        key_path = os.path.join(key_dir, ".history_hmac_key")

        # 旧路径（向后兼容：存在时迁移到新路径）
        old_key_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", ".history_hmac_key"
        )

        try:
            os.makedirs(key_dir, exist_ok=True)
            # 迁移：旧密钥存在且新密钥不存在 → 复制到新路径
            if not os.path.exists(key_path) and os.path.exists(old_key_path):
                with open(old_key_path, encoding="utf-8") as f:
                    old_key = f.read().strip()
                if old_key:
                    with open(key_path, "w", encoding="utf-8") as f:
                        f.write(old_key)
                    with contextlib.suppress(OSError):
                        os.chmod(key_path, 0o600)
                    logger.info("[history_db] HMAC 密钥已从 data/ 迁移到用户配置目录")

            if os.path.exists(key_path):
                with open(key_path, encoding="utf-8") as f:
                    return f.read().strip().encode("utf-8")

            # 首次生成
            import secrets

            new_key = secrets.token_urlsafe(48)
            with open(key_path, "w", encoding="utf-8") as f:
                f.write(new_key)
            with contextlib.suppress(OSError):
                os.chmod(key_path, 0o600)
            return new_key.encode("utf-8")
        except OSError:
            # 回退到固定密钥（仅在文件系统不可用时）
            return hashlib.sha256(b"tts-multimodel-history-fallback").digest()

    def _compute_and_store_hmac(self, conn: Any, rowid: int, record: dict[str, Any]) -> None:
        """P2: 计算并存储记录的 HMAC 链。

        Args:
            conn: 数据库连接（在当前事务内）。
            rowid: 刚插入的记录 ID。
            record: 记录字典。
        """
        import hashlib
        import hmac as _hmac

        try:
            secret = self._get_hmac_secret()
            # 获取上一条记录的 HMAC（链头）
            cursor = conn.execute(
                "SELECT record_hmac FROM generation_history WHERE id < ? ORDER BY id DESC LIMIT 1", (rowid,)
            )
            row = cursor.fetchone()
            prev_hash = row[0] if row else ""

            # 从落库行取实际值（已是加密后的 text_preview），保证与校验口径一致，避免加密导致链断裂
            rec = conn.execute(
                "SELECT filename, filepath, created_at, engine, text_preview FROM generation_history WHERE id = ?",
                (rowid,),
            ).fetchone()
            if rec is None:
                return
            filename, filepath, created_at, engine, text_preview = rec
            record_str = f"{filename}|{filepath}|{created_at}|{engine}|{text_preview}"
            record_hash = hashlib.sha256(record_str.encode("utf-8")).hexdigest()

            # 计算 HMAC: HMAC(secret, prev_hash + record_hash)
            hmac_value = _hmac.new(secret, f"{prev_hash}{record_hash}".encode(), hashlib.sha256).hexdigest()

            conn.execute(
                "UPDATE generation_history SET prev_hash = ?, record_hmac = ? WHERE id = ?",
                (prev_hash, hmac_value, rowid),
            )
        except Exception as exc:
            logger.warning("[history_db] HMAC 链计算失败（已忽略）: %s", exc)

    def _recompute_chain_from(self, start_id: int) -> int:
        """数据治理评估（v2.2.1）：从指定 id 开始重算 HMAC 链。

        删除记录后，后继节点的 prev_hash 会指向已删除的记录，导致链断裂。
        本方法从 start_id（含）开始逐条重新计算 prev_hash 和 record_hmac，
        维护链连续性。

        Args:
            start_id: 起始记录 id（含）。

        Returns:
            重算的记录数。
        """
        import hashlib
        import hmac as _hmac

        try:
            secret = self._get_hmac_secret()
        except Exception as exc:
            logger.warning("[history_db] HMAC 密钥获取失败，跳过重算: %s", exc)
            return 0

        try:
            with self._transaction() as conn:
                # 获取 start_id 之前最后一条记录的 HMAC 作为链头
                prev_row = conn.execute(
                    "SELECT record_hmac FROM generation_history WHERE id < ? ORDER BY id DESC LIMIT 1",
                    (start_id,),
                ).fetchone()
                prev_hash = prev_row[0] if prev_row and prev_row[0] else ""

                rows = conn.execute(
                    "SELECT id, filename, filepath, created_at, engine, text_preview "
                    "FROM generation_history WHERE id >= ? ORDER BY id ASC",
                    (start_id,),
                ).fetchall()
                count = 0
                for row in rows:
                    rowid, filename, filepath, created_at, engine, text_preview = row
                    record_str = f"{filename}|{filepath}|{created_at}|{engine}|{text_preview}"
                    record_hash = hashlib.sha256(record_str.encode("utf-8")).hexdigest()
                    hmac_value = _hmac.new(secret, f"{prev_hash}{record_hash}".encode(), hashlib.sha256).hexdigest()
                    conn.execute(
                        "UPDATE generation_history SET prev_hash = ?, record_hmac = ? WHERE id = ?",
                        (prev_hash, hmac_value, rowid),
                    )
                    prev_hash = hmac_value
                    count += 1
                if count:
                    logger.debug("[history_db] 已从 id=%s 重算 HMAC 链 %d 条", start_id, count)
                return count
        except Exception as exc:
            logger.warning("[history_db] HMAC 链重算失败（已忽略）: %s", exc)
            return 0

    def purge_expired(self, retention_days: int) -> int:
        """H3：按留存期限清理过期历史记录及其音频文件。

        Args:
            retention_days: 保留天数；<=0 表示不清理（永久保留）。

        Returns:
            实际删除的记录数。
        """
        if retention_days <= 0:
            return 0
        cutoff = time.time() - retention_days * 86400
        try:
            cursor = self._execute(
                "SELECT id, filepath FROM generation_history WHERE created_timestamp < ?",
                (cutoff,),
            )
            rows = cursor.fetchall()
        except Exception as exc:  # noqa: BLE001
            logger.warning("[history_db] 留存清理查询失败: %s", exc)
            return 0
        deleted = 0
        min_deleted_id: int | None = None
        for row in rows:
            _id, filepath = row["id"], row["filepath"]
            try:
                with self._transaction() as conn:
                    conn.execute("DELETE FROM generation_history WHERE id = ?", (_id,))
                deleted += 1
                if min_deleted_id is None or _id < min_deleted_id:
                    min_deleted_id = _id
            except Exception as exc:  # noqa: BLE001
                logger.warning("[history_db] 留存清理删除记录 %s 失败: %s", _id, exc)
                continue
            if filepath and os.path.exists(filepath):
                try:
                    os.remove(filepath)
                except OSError as exc:
                    logger.debug("[history_db] 留存清理删除文件 %s 失败: %s", filepath, exc)
        if deleted:
            logger.info("[history_db] 留存清理已删除 %d 条超过 %d 天的记录", deleted, retention_days)
            # 数据治理评估（v2.2.1）：删除后重算 HMAC 链，避免后继节点断链
            if min_deleted_id is not None:
                self._recompute_chain_from(min_deleted_id)
        return deleted

    def _ensure_meta_kv_table(self) -> None:
        """惰性创建 meta_kv 表（幂等）。"""
        with self._transaction() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS meta_kv (key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    def save_kv(self, key: str, value: str) -> None:
        """写入/更新一个 KV（UPSERT）。

        Args:
            key: 键。
            value: 值（字符串；数字请先 str()）。
        """
        self._ensure_meta_kv_table()
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO meta_kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def load_kv(self, key: str) -> str | None:
        """读取一个 KV，不存在返回 None。

        Args:
            key: 键。

        Returns:
            str | None: 值或 None。
        """
        try:
            self._ensure_meta_kv_table()
            cursor = self._execute("SELECT value FROM meta_kv WHERE key = ?", (key,))
            row = cursor.fetchone()
            return row["value"] if row else None
        except Exception as exc:  # noqa: BLE001
            logger.debug("[history_db] load_kv(%s) 失败: %s", key, exc)
            return None

    def save_metric_counters(self, counters: dict[str, int]) -> None:
        """批量持久化累计计数器。

        Args:
            counters: 指标名 → 整数值。
        """
        for k, v in counters.items():
            try:
                self.save_kv(f"metric:{k}", str(int(v)))
            except Exception as exc:  # noqa: BLE001
                logger.debug("[history_db] save_metric_counters(%s) 失败: %s", k, exc)

    def load_metric_counters(self) -> dict[str, int]:
        """读取全部持久化的累计计数器。

        Returns:
            dict[str, int]: 指标名 → 整数值（解析失败的项跳过）。
        """
        result: dict[str, int] = {}
        try:
            self._ensure_meta_kv_table()
            cursor = self._execute("SELECT key, value FROM meta_kv WHERE key LIKE 'metric:%'")
            for row in cursor.fetchall():
                name = row["key"].split(":", 1)[-1]
                try:
                    result[name] = int(row["value"])
                except (ValueError, TypeError):
                    continue
        except Exception as exc:  # noqa: BLE001
            logger.debug("[history_db] load_metric_counters 失败: %s", exc)
        return result

    def verify_chain_integrity(self) -> dict[str, Any]:
        """P2: 验证历史记录 HMAC 链的完整性。

        Returns:
            包含 verified、total、tampered_count、first_tampered_id 的字典。
        """
        import hashlib
        import hmac as _hmac

        try:
            secret = self._get_hmac_secret()
        except Exception as exc:
            return {"verified": False, "error": f"HMAC 密钥获取失败: {exc}"}

        cursor = self._execute(
            "SELECT id, filename, filepath, created_at, engine, text_preview, prev_hash, record_hmac FROM generation_history ORDER BY id ASC"
        )
        rows = cursor.fetchall()

        prev_hash = ""
        tampered: list[int] = []
        for row in rows:
            rowid, filename, filepath, created_at, engine, text_preview, stored_prev_hash, stored_hmac = row
            record_str = f"{filename}|{filepath}|{created_at}|{engine}|{text_preview}"
            record_hash = hashlib.sha256(record_str.encode("utf-8")).hexdigest()
            expected_hmac = _hmac.new(secret, f"{prev_hash}{record_hash}".encode(), hashlib.sha256).hexdigest()

            if stored_prev_hash != prev_hash or stored_hmac != expected_hmac:
                tampered.append(rowid)

            prev_hash = stored_hmac if stored_hmac else expected_hmac

        return {
            "verified": len(tampered) == 0,
            "total": len(rows),
            "tampered_count": len(tampered),
            "first_tampered_id": tampered[0] if tampered else None,
        }

    def insert_batch(self, records: list[dict[str, Any]]) -> int:
        """批量插入多条生成记录（INSERT OR REPLACE 语义）。

        H-R5 分块处理：按 _CHUNK_SIZE=500 条分块执行 executemany，
        避免 SQL 参数数量超过 SQLITE_MAX_VARIABLE_NUMBER 限制。
        所有记录使用相同的时间戳（now），保证批量插入的时间一致性。

        Args:
            records: 生成记录字典列表，每个 dict 字段参考 _INSERT_FIELDS，
                缺失字段由 _build_record_tuple 回填默认值。空列表直接返回 0。

        Returns:
            int: 实际插入 / REPLACE 的记录总数。
        """
        if not records:
            return 0
        now = time.time()
        total_inserted = 0
        # H-R5: 分块执行，每块 _CHUNK_SIZE 条
        for chunk_start in range(0, len(records), _CHUNK_SIZE):
            chunk = records[chunk_start : chunk_start + _CHUNK_SIZE]
            params_list: list[tuple[Any, ...]] = [self._build_record_tuple(r, timestamp=now) for r in chunk]
            with self._transaction() as conn:
                conn.executemany(_INSERT_SQL, params_list)
                # 数据治理评估（v2.2.1）：批量插入后补算 HMAC 链
                # 原实现仅单条 insert() 计算 HMAC，sync 批量路径不计算 → 仅 19/137 有链。
                # 现通过 filepath（UNIQUE 键）回查 rowid，逐条补算。
                for r in chunk:
                    fp = r.get("filepath")
                    if fp:
                        row = conn.execute("SELECT id FROM generation_history WHERE filepath = ?", (fp,)).fetchone()
                        if row:
                            self._compute_and_store_hmac(conn, row[0], r)
                total_inserted += len(chunk)
        return total_inserted
