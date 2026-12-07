# SPDX-FileCopyrightText: Copyright (c) 2024-2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS-03：生成历史数据库门面。

原 2,823 行模块按职责拆为：

- ``history_db_common``：常量、PII 加密、``_TimedConnection``
- ``history_db_connection``：连接池/事务/过滤条件
- ``history_db_schema``：建表/迁移/索引/FTS
- ``history_db_write``：记录构造与写入
- ``history_db_integrity``：HMAC 链/KV/指标
- ``history_db_query``：查询/分页/计数
- ``history_db_mutation``：删除/隐藏/恢复/文件清理
- ``history_db_stats``：统计与 JSON 迁移

公共导入路径保持不变：``from ...history_db import HistoryDatabase, get_history_db``。
"""

from __future__ import annotations

import threading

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
from .history_db_connection import HistoryConnectionMixin
from .history_db_integrity import HistoryIntegrityMixin
from .history_db_mutation import HistoryMutationMixin
from .history_db_query import HistoryQueryMixin
from .history_db_schema import HistorySchemaMixin
from .history_db_stats import HistoryStatsMixin
from .history_db_write import HistoryWriteMixin


class HistoryDatabase(
    HistoryConnectionMixin,
    HistorySchemaMixin,
    HistoryWriteMixin,
    HistoryIntegrityMixin,
    HistoryQueryMixin,
    HistoryMutationMixin,
    HistoryStatsMixin,
):
    """基于 SQLite 的生成历史记录索引（TTS-03 拆分后的组合门面）。"""


_history_db: HistoryDatabase | None = None
_singleton_lock = threading.Lock()  # H-R3: 保护单例创建


def get_history_db() -> HistoryDatabase:
    """获取全局 HistoryDatabase 单例实例（线程安全双重检查锁定）。

    单例模式确保全应用共享同一个数据库连接池和索引，避免多线程各自实例化
    导致连接泄漏和数据不一致。首次调用时自动创建数据目录、运行 JSON 迁移，
    并按统一留存口径 ``get_effective_retention_days()`` 执行一次留存清理
    （删 DB 记录 + 关联音频文件，0=永久保留不清理）。

    数据治理评估（v2.2.1）修正：原实现同时调用 ``prune_old_records(keep_days)``
    （只删 DB）与 lifespan 中的 ``purge_expired(pii_retention_days)``（删 DB+音频），
    两条路径语义相反且冲突。现统一为单例创建时调用一次 ``purge_expired``，
    lifespan 中不再重复调用。

    Returns:
        HistoryDatabase: 全局共享的历史记录数据库实例。
    """
    global _history_db
    if _history_db is None:
        with _singleton_lock:
            # 双重检查，避免锁内重复创建
            if _history_db is None:
                from .config import get_effective_retention_days, get_history_db_path

                # 路径优先级：TTS_HISTORY_DB_PATH 环境变量 > config.yaml history.db_path
                # > data/history.db 默认值。环境变量用于容器持久化卷挂载场景；
                # config.yaml 由"死配置"改为可治理的单一事实来源。
                db_path = os.environ.get("TTS_HISTORY_DB_PATH") or get_history_db_path()
                os.makedirs(os.path.dirname(db_path), exist_ok=True)
                _history_db = HistoryDatabase(db_path)
                # Run JSON migration on first initialization
                _history_db._migrate_from_json()

                # 统一留存清理：pii_retention_days 优先，回退 keep_days，0=不清理
                # purge_expired 同时删除 DB 记录与关联音频文件（避免孤儿文件）
                try:
                    retention = get_effective_retention_days()
                    if retention > 0:
                        purged = _history_db.purge_expired(retention)
                        if purged:
                            logger.info(f"[history_db] 启动留存清理：已删除 {purged} 条超过 {retention} 天的记录及音频")
                except Exception as e:  # nosec B110 - 清理失败不应阻断启动
                    logger.warning(f"[history_db] 启动留存清理失败（已忽略）: {e}")

                # 数据治理评估（v2.2.1）：启动时校验 HMAC 链完整性
                # 原实现 verify_chain_integrity 零调用（只写不验），链断裂无人发现。
                # 现启动时自动校验，发现篡改记录 WARNING 日志（不阻断启动）。
                try:
                    chain_result = _history_db.verify_chain_integrity()
                    if not chain_result.get("verified", True):
                        logger.warning(
                            "[history_db] HMAC 链校验未通过：total=%s tampered=%s first_tampered_id=%s",
                            chain_result.get("total"),
                            chain_result.get("tampered_count"),
                            chain_result.get("first_tampered_id"),
                        )
                    else:
                        logger.debug("[history_db] HMAC 链校验通过：%s 条记录", chain_result.get("total"))
                except Exception as e:  # nosec B110 - 链校验失败不应阻断启动
                    logger.warning(f"[history_db] HMAC 链校验异常（已忽略）: {e}")

                # 数据治理评估（v2.2.1）：一次性 HMAC 链回填
                # 历史数据仅 19/137 条有 HMAC 且链已断裂（批量插入路径原不计算 HMAC）。
                # 检测到空 HMAC 记录时全量重算链，并用 meta_kv 标记避免重复执行。
                try:
                    backfill_done = _history_db.load_kv("hmac_backfill_done")
                    if not backfill_done:
                        empty_hmac = _history_db._execute(
                            "SELECT COUNT(*) FROM generation_history WHERE record_hmac IS NULL OR record_hmac = ''"
                        ).fetchone()[0]
                        if empty_hmac > 0:
                            logger.info("[history_db] 检测到 %d 条无 HMAC 记录，执行全量链回填", empty_hmac)
                            recomputed = _history_db._recompute_chain_from(0)
                            _history_db.save_kv("hmac_backfill_done", "1")
                            logger.info("[history_db] HMAC 链回填完成：重算 %d 条记录", recomputed)
                except Exception as e:  # nosec B110 - 回填失败不应阻断启动
                    logger.warning(f"[history_db] HMAC 链回填异常（已忽略）: {e}")
    return _history_db


def create_history_db(output_dir: str) -> HistoryDatabase:
    """创建一个新的 HistoryDatabase 实例（工厂函数，用于测试场景）。

    不依赖全局单例状态，在指定目录下创建 history.db 文件。

    Args:
        output_dir: 数据库文件所在目录路径。

    Returns:
        HistoryDatabase: 新创建的历史记录数据库实例。
    """
    db_path = os.path.join(output_dir, "history.db")
    return HistoryDatabase(db_path)


__all__ = ["HistoryDatabase", "get_history_db", "create_history_db", "close_all_connections"]


import sys as _sys
import types as _types

from . import history_db_common as _history_db_common
from . import history_db_connection as _history_db_connection
from . import history_db_integrity as _history_db_integrity
from . import history_db_mutation as _history_db_mutation
from . import history_db_query as _history_db_query
from . import history_db_schema as _history_db_schema
from . import history_db_stats as _history_db_stats
from . import history_db_write as _history_db_write

_IMPLEMENTATIONS = (
    _history_db_common,
    _history_db_connection,
    _history_db_schema,
    _history_db_write,
    _history_db_integrity,
    _history_db_query,
    _history_db_mutation,
    _history_db_stats,
)


class _HistoryDBModule(_types.ModuleType):
    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        for module in _IMPLEMENTATIONS:
            if name in module.__dict__:
                setattr(module, name, value)


_sys.modules[__name__].__class__ = _HistoryDBModule
