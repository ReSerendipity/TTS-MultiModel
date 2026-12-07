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


class HistorySchemaMixin:
    """建表、迁移、索引与 FTS。"""

    # 组合属性：由其他 Mixin / 最终类提供，此处仅声明类型（annotation-only，运行期无效果）
    _VERSIONED_MIGRATIONS: Any
    _execute: Any
    _get_connection: Any
    _transaction: Any

    def _ensure_table(self) -> None:
        """创建 generation_history 表（如果不存在）。

        包含 25 个字段：主键 id、文件名、文件路径（UNIQUE）、创建时间、文件大小、
        生成时长、文本预览、引擎、模型类型/大小、语言、音色名、输出格式、
        温度/种子/速度参数、成功标志、错误信息、降级标志、标签、隐藏标志、
        时间戳、文件缺失标志。
        """
        with self._transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS generation_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    filepath TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL DEFAULT '',
                    file_size_bytes INTEGER NOT NULL DEFAULT 0,
                    duration_seconds REAL,
                    text_preview TEXT NOT NULL DEFAULT '',
                    engine TEXT NOT NULL DEFAULT 'unknown',
                    model_type TEXT,
                    model_size TEXT,
                    lang TEXT DEFAULT 'zh',
                    persona_name TEXT,
                    output_format TEXT DEFAULT 'wav',
                    temperature REAL DEFAULT 0.9,
                    seed INTEGER DEFAULT 42,
                    speed REAL DEFAULT 1.0,
                    is_success INTEGER NOT NULL DEFAULT 1,
                    error_msg TEXT,
                    is_degraded INTEGER NOT NULL DEFAULT 0,
                    tags TEXT DEFAULT '',
                    hidden INTEGER NOT NULL DEFAULT 0,
                    created_timestamp REAL NOT NULL DEFAULT 0,
                    file_missing INTEGER NOT NULL DEFAULT 0,
                    rtf REAL,
                    engine_version TEXT DEFAULT '',
                    persona_version TEXT DEFAULT '',
                    vram_peak_mb REAL DEFAULT 0
                )
            """)

    def _migrate_add_column(self, column: str, column_def: str) -> None:
        """通用列迁移：探测列是否存在，缺失时 ALTER TABLE 补齐（消除三处重复）。

        REFACTOR: [H-R6] 统一 add-column 迁移逻辑。原 _migrate_add_hidden_column /
        _migrate_add_created_timestamp_column / _migrate_add_file_missing_column 三处
        使用完全相同的"SELECT col LIMIT 1 -> 捕获 OperationalError -> ALTER TABLE"模式，
        仅列名与 DDL 不同。抽取为单一 helper 后新增列迁移只需一行调用。

        Args:
            column: 待检测/添加的列名（如 ``"hidden"``）。
            column_def: ALTER TABLE ADD COLUMN 的完整列定义，含类型与默认值
                （如 ``"INTEGER NOT NULL DEFAULT 0"``）。
        """
        try:
            cursor = self._execute(f"SELECT {column} FROM generation_history LIMIT 1")  # nosec B608: column 仅由内部迁移调用方传入字面量（hidden/created_timestamp/file_missing/prev_hash/record_hmac），无外部输入
            cursor.fetchall()
        except sqlite3.OperationalError:
            with self._transaction() as conn:
                conn.execute(f"ALTER TABLE generation_history ADD COLUMN {column} {column_def}")
            logger.info("数据库迁移: 已添加 '%s' 列", column)

    def _migrate_add_hidden_column(self) -> None:
        """数据库迁移：添加 'hidden' 列（兼容隐藏/显示功能引入前的旧库）。"""
        self._migrate_add_column("hidden", "INTEGER NOT NULL DEFAULT 0")

    def _migrate_add_created_timestamp_column(self) -> None:
        """数据库迁移：添加 'created_timestamp' 列（Unix 秒级时间戳）。"""
        self._migrate_add_column("created_timestamp", "REAL NOT NULL DEFAULT 0")

    def _migrate_add_file_missing_column(self) -> None:
        """数据库迁移：添加 'file_missing' 列（1 表示磁盘文件不存在）。"""
        self._migrate_add_column("file_missing", "INTEGER NOT NULL DEFAULT 0")

    def _migrate_add_hmac_columns(self) -> None:
        """P2 安全修复：添加 HMAC 链防篡改列。

        添加 prev_hash 和 record_hmac 列，用于构建记录间哈希链，
        防止通过 DB Browser 等工具直接篡改历史记录。
        """
        self._migrate_add_column("prev_hash", "TEXT DEFAULT ''")
        self._migrate_add_column("record_hmac", "TEXT DEFAULT ''")

    def _ensure_migrations_table(self) -> None:
        """创建 _schema_migrations 版本追踪表（幂等）。"""
        self._execute("""
            CREATE TABLE IF NOT EXISTS _schema_migrations (
                version TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)

    def _migrate_add_rtf_column(self) -> None:
        """P2-7：添加 rtf 列（实时率指标，支持质量趋势监控）。"""
        self._migrate_add_column("rtf", "REAL")

    def _migrate_add_lineage_columns(self) -> None:
        """Q3-8：添加血缘扩展列（engine_version / persona_version / vram_peak_mb）。

        数据治理评估指出 generation_history 缺引擎版本、音色版本与显存峰值，
        无法定位"某次合成用的是哪个模型版本"。三列均为可选（旧记录回填默认值），
        不破坏现有 schema 与查询。
        """
        self._migrate_add_column("engine_version", "TEXT DEFAULT ''")
        self._migrate_add_column("persona_version", "TEXT DEFAULT ''")
        self._migrate_add_column("vram_peak_mb", "REAL DEFAULT 0")

    def _migrate_add_deleted_at_column(self) -> None:
        """软删除回收站：添加 'deleted_at' 列（保留时间戳，支持按保留期清理）。

        deleted_at 为 ISO 字符串（UTC，``datetime('now')`` 格式），NULL 表示
        未删除 / 已恢复。隐藏（hidden=1）记录若 deleted_at 非空即进入回收站
        并参与按保留期（默认 30 天）的物理清理。
        """
        self._migrate_add_column("deleted_at", "TEXT DEFAULT NULL")

    def _migrate_add_feedback_columns(self) -> None:
        """P2-#8：添加用户反馈字段（rating/liked/note/at）。

        记录生成音频后用户的主观反馈（点赞/点踩/星级/备注），用于后续质量回归
        与 bad-case 挖掘。四列均可空，旧记录默认 NULL/''，不影响既有查询与写入。
        """
        self._migrate_add_column("feedback_rating", "INTEGER")
        self._migrate_add_column("feedback_liked", "INTEGER")
        self._migrate_add_column("feedback_note", "TEXT DEFAULT ''")
        self._migrate_add_column("feedback_at", "TEXT")

    def set_feedback(
        self,
        record_id: int,
        rating: int | None = None,
        liked: int | None = None,
        note: str | None = None,
    ) -> bool:
        """为指定历史记录写入/更新用户反馈。

        Args:
            record_id: generation_history.id。
            rating: 可选星级 1..5（或 -1/+1）；None 表示不修改该列。
            liked: 可选 0=踩 / 1=赞；None 表示不修改。
            note: 可选文字备注；None 表示不修改。

        Returns:
            True 表示命中并更新了一行；False 表示记录不存在。
        """
        sets: list[str] = ["feedback_at = datetime('now')"]
        params: list[Any] = []
        if rating is not None:
            sets.append("feedback_rating = ?")
            params.append(rating)
        if liked is not None:
            sets.append("feedback_liked = ?")
            params.append(liked)
        if note is not None:
            sets.append("feedback_note = ?")
            params.append(note)
        params.append(record_id)
        with self._transaction() as conn:
            cur = conn.execute(
                f"UPDATE generation_history SET {', '.join(sets)} WHERE id = ?",  # nosec B608: sets 全部由内部字面量拼出
                params,
            )
            return cur.rowcount > 0

    def _run_versioned_migrations(self) -> None:
        """按版本顺序执行未执行的迁移，并记录到 _schema_migrations 表。

        替代原 __init__ 中直接调用各 _migrate_add_* 方法的运行时探测模式。
        每个迁移执行前检查版本表，已执行则跳过；执行成功后记录版本号。
        现有 _migrate_add_column 仍为幂等探测，重复执行安全。
        """
        self._ensure_migrations_table()
        applied = {row[0] for row in self._execute("SELECT version FROM _schema_migrations").fetchall()}

        for version, description, method_name in self._VERSIONED_MIGRATIONS:
            if version in applied:
                continue
            method = getattr(self, method_name, None)
            if method is None:
                logger.warning("版本化迁移 %s 对应方法 %s 不存在，跳过", version, method_name)
                continue
            try:
                method()
                with self._transaction() as conn:
                    conn.execute(
                        "INSERT OR IGNORE INTO _schema_migrations (version, description) VALUES (?, ?)",
                        (version, description),
                    )
                logger.info("版本化迁移已执行: %s (%s)", version, description)
            except Exception as e:
                logger.error("版本化迁移 %s 失败: %s", version, e)
                raise

    def _ensure_indexes(self) -> None:
        """创建常用查询模式所需的索引（如果不存在）。

        创建的索引包括：
        - idx_history_created_at: 按创建时间倒序
        - idx_history_engine: 按引擎过滤
        - idx_history_persona: 按音色名过滤
        - idx_history_engine_created: 引擎 + 创建时间复合索引
        - idx_history_persona_created: 音色 + 创建时间复合索引
        - idx_history_is_success: 按成功状态过滤
        - idx_history_hidden: 按隐藏状态过滤
        - idx_history_created_timestamp: 按 Unix 时间戳倒序
        - idx_history_file_missing: 按文件缺失标志过滤
        """
        indexes: list[tuple[str, str]] = [
            ("idx_history_created_at", "generation_history(created_at DESC)"),
            ("idx_history_engine", "generation_history(engine)"),
            ("idx_history_persona", "generation_history(persona_name)"),
            ("idx_history_engine_created", "generation_history(engine, created_at DESC)"),
            ("idx_history_persona_created", "generation_history(persona_name, created_at DESC)"),
            ("idx_history_is_success", "generation_history(is_success)"),
            # REFACTOR: [I2-1] 移除 idx_history_filepath — filepath UNIQUE 约束已自带索引
            ("idx_history_hidden", "generation_history(hidden)"),
            ("idx_history_created_timestamp", "generation_history(created_timestamp DESC)"),
            ("idx_history_file_missing", "generation_history(file_missing)"),
        ]
        with self._transaction() as conn:
            for name, columns in indexes:
                conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {columns}")

    def _optimize_pragmas(self) -> None:
        """执行 PRAGMA optimize 优化数据库查询计划。

        SQLite 的 PRAGMA optimize 会分析表统计信息并优化索引选择，
        在数据库刚打开时调用一次即可，失败仅记录 debug 日志。
        """
        conn = self._get_connection()
        # optimize PRAGMA 需要单独处理（值=0 时执行 PRAGMA optimize）
        try:
            conn.execute("PRAGMA optimize")
        except sqlite3.DatabaseError as e:
            logger.debug(f"设置 PRAGMA optimize 失败: {e}")

    def _ensure_fts(self) -> None:
        """[H-R6] 创建/修复 FTS5 全文索引（external-content + trigram 分词）。

        设计要点：
        - **外部内容表**：``content='generation_history', content_rowid='id'``，
          FTS 表不重复存储正文，仅存倒排索引，磁盘开销极小。
        - **trigram 分词**：支持任意脚本（含中文）的大小写不敏感子串匹配，
          语义与现有 ``LOWER(col) LIKE '%kw%'`` 对齐（需 ≥3 字符）。
        - **三个触发器**（ai/ad/au）：在主表 INSERT/DELETE/UPDATE 时同步维护
          索引；配合 recursive_triggers=ON，INSERT OR REPLACE 的隐式 DELETE 也能
          正确清理旧索引项。
        - **启动时 rebuild**：``INSERT INTO fts(fts) VALUES('rebuild')`` 从主表全量
          重建索引，保证旧库（FTS 引入前已有数据）与运行中任何潜在不一致
          在重启后自愈（历史表量级下 rebuild 代价可忽）。

        降级策略：若 SQLite 未启用 FTS5 或 trigram（旧构建/嵌入式环境），
        捕获 OperationalError，``_fts_enabled`` 保持 False，所有搜索静默回退
        LIKE 全表扫描（行为与优化前完全一致）。FTS 仅为加速，不影响正确性。
        """
        try:
            with self._transaction() as conn:
                conn.execute(
                    f"""
                    CREATE VIRTUAL TABLE IF NOT EXISTS {_FTS_TABLE} USING fts5(
                        filename, text_preview,
                        content='generation_history', content_rowid='id',
                        tokenize='trigram'
                    )
                    """
                )
                # 同步触发器：INSERT / DELETE / UPDATE
                conn.execute(
                    f"CREATE TRIGGER IF NOT EXISTS generation_history_ai "  # nosec B608: DDL 仅拼接模块常量 _FTS_TABLE
                    f"AFTER INSERT ON generation_history BEGIN "
                    f"INSERT INTO {_FTS_TABLE}(rowid, filename, text_preview) "
                    f"VALUES (new.id, new.filename, new.text_preview); "
                    f"END"
                )
                conn.execute(
                    f"CREATE TRIGGER IF NOT EXISTS generation_history_ad "  # nosec B608: DDL 仅拼接模块常量 _FTS_TABLE
                    f"AFTER DELETE ON generation_history BEGIN "
                    f"INSERT INTO {_FTS_TABLE}({_FTS_TABLE}, rowid, filename, text_preview) "
                    f"VALUES('delete', old.id, old.filename, old.text_preview); "
                    f"END"
                )
                conn.execute(
                    f"CREATE TRIGGER IF NOT EXISTS generation_history_au "  # nosec B608: DDL 仅拼接模块常量 _FTS_TABLE
                    f"AFTER UPDATE ON generation_history BEGIN "
                    f"INSERT INTO {_FTS_TABLE}({_FTS_TABLE}, rowid, filename, text_preview) "
                    f"VALUES('delete', old.id, old.filename, old.text_preview); "
                    f"INSERT INTO {_FTS_TABLE}(rowid, filename, text_preview) "
                    f"VALUES (new.id, new.filename, new.text_preview); "
                    f"END"
                )
                # 全量重建索引，保证与主表一致（含旧库回填）
                conn.execute(f"INSERT INTO {_FTS_TABLE}({_FTS_TABLE}) VALUES('rebuild')")  # nosec B608: 仅拼接模块常量 _FTS_TABLE
            self._fts_enabled = True
            logger.info("[history_db] FTS5 全文索引已就绪（trigram 分词）")
        except sqlite3.OperationalError as e:
            self._fts_enabled = False
            logger.info("[history_db] FTS5/trigram 不可用（%s），搜索回退 LIKE 全表扫描", e)
        except Exception as e:
            self._fts_enabled = False
            logger.warning("[history_db] FTS5 初始化异常（%s），搜索回退 LIKE", e)
