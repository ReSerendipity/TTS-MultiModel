# SPDX-FileCopyrightText: Copyright (c) 2024-2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS-03：``history_db`` 拆分模块，仅承载 HistoryDatabase 的一组方法。"""

from __future__ import annotations

import threading
from contextlib import contextmanager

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


class HistoryConnectionMixin:
    """连接、事务、过滤条件与慢查询。"""

    # 组合属性：由其他 Mixin / 最终类提供，此处仅声明类型（annotation-only，运行期无效果）
    _ensure_fts: Any
    _ensure_indexes: Any
    _ensure_table: Any
    _optimize_pragmas: Any
    _run_versioned_migrations: Any

    _db_path: str
    _thread_local: threading.local
    last_sync_mtime: float
    _all_connections: set[sqlite3.Connection]
    _connections_lock: threading.Lock
    _fts_enabled: bool
    _VERSIONED_MIGRATIONS: list[tuple[str, str, str]] = [
        ("v001_hidden", "添加 hidden 列（隐藏/显示功能）", "_migrate_add_hidden_column"),
        ("v002_created_timestamp", "添加 created_timestamp 列（Unix 时间戳）", "_migrate_add_created_timestamp_column"),
        ("v003_file_missing", "添加 file_missing 列（磁盘文件缺失标记）", "_migrate_add_file_missing_column"),
        ("v004_hmac_chain", "添加 HMAC 链列（prev_hash + record_hmac）", "_migrate_add_hmac_columns"),
        ("v005_rtf", "添加 rtf 列（实时率质量指标）", "_migrate_add_rtf_column"),
        (
            "v006_lineage",
            "添加血缘扩展列（engine_version/persona_version/vram_peak_mb）",
            "_migrate_add_lineage_columns",
        ),
        (
            "v007_deleted_at",
            "添加 deleted_at 列（回收站保留时间戳，支持按保留期清理）",
            "_migrate_add_deleted_at_column",
        ),
        (
            "v008_feedback",
            "添加反馈字段（feedback_rating/feedback_liked/feedback_note/feedback_at）",
            "_migrate_add_feedback_columns",
        ),
    ]

    def __init__(self, db_path: str) -> None:
        """初始化历史记录数据库实例。

        线程本地连接池：每个线程首次访问时创建独立的 sqlite3.Connection，
        存入 ``_thread_local.connection``，后续同线程复用，避免多线程共享
        同一连接导致的 SQLite 互斥错误。

        ``_all_connections`` 集合 + ``_connections_lock``：
        追踪所有线程创建过的连接，用于应用退出时 ``close_all()`` 统一回收，
        防止长生命周期线程持有的连接泄漏（会导致 WAL 文件无法 checkpoint、
        数据库文件异常膨胀）。

        损坏数据库自动重建：
        首次连接若触发 ``sqlite3.DatabaseError``（文件损坏 / 不完整写入），
        自动将损坏文件重命名为 ``{db_path}.corrupted[.timestamp]``，再创建
        全新的空库并重建表结构，保障服务可用性优先。

        Args:
            db_path: SQLite 数据库文件的绝对路径。所在目录若不存在会在
                连接时由 SQLite 自动创建父目录（依赖 os.makedirs，由调用方
                如 get_history_db() 负责）。
        """
        self._db_path = db_path
        self._thread_local = threading.local()
        self.last_sync_mtime: float = 0.0
        # H-R3: 用 set 追踪所有线程连接，支持 close_all()
        # 修订：原使用 weakref.WeakSet，但 sqlite3.Connection 是 C 扩展类型，
        # 不支持 __weakref__ 槽位，WeakSet.add() 会抛 TypeError。
        # 改为普通 set + 显式 close()/close_all() 清理，由调用方负责生命周期。
        self._all_connections: set[sqlite3.Connection] = set()
        self._connections_lock = threading.Lock()
        # 慢查询可度量基线（后端服务设计评估 P1）：阈值来自 config.yaml
        # history.slow_query_log_ms（默认 200ms，<=0 关闭）；进程内累计计数。
        try:
            from .config import get_slow_query_log_ms

            self._slow_query_log_ms = get_slow_query_log_ms()
        except Exception:  # noqa: BLE001 — 配置不可用时退回内置默认值
            self._slow_query_log_ms = 200
        self._slow_query_count = 0
        self._slow_query_lock = threading.Lock()
        # H-R6: FTS5 可用性在 _ensure_fts() 中探测并缓存；False 时搜索回退 LIKE。
        self._fts_enabled = False
        self._ensure_table()
        # P2-8：版本化迁移替代运行时探测式迁移
        self._run_versioned_migrations()
        self._optimize_pragmas()
        self._ensure_indexes()
        self._ensure_fts()

    def _apply_pragmas(self, conn: sqlite3.Connection) -> None:
        """[H-R3] 统一应用 PRAGMA 配置到新连接，消除重复代码。

        在每个新连接上设置 WAL 模式、busy_timeout、cache_size、mmap_size 等性能参数。
        单个 PRAGMA 设置失败仅记录 debug 日志，不影响其他 PRAGMA 继续执行。

        Args:
            conn: 待配置的 sqlite3.Connection 实例。
        """
        for pragma, value in _PRAGMA_CONFIG.items():
            try:
                conn.execute(f"PRAGMA {pragma}={value}")
            except sqlite3.DatabaseError as e:
                logger.debug(f"设置 PRAGMA {pragma}={value} 失败: {e}")

    def _get_connection(self) -> sqlite3.Connection:
        """获取线程本地缓存连接，首次访问时自动创建。

        线程本地连接池设计：每个线程首次访问时创建独立的 sqlite3.Connection，
        存入 ``_thread_local.connection``，后续同线程复用，避免多线程共享
        同一连接导致的 SQLite 互斥错误。

        损坏数据库自动恢复策略：
        1. 首选 ``os.rename`` 将损坏的 db 文件重命名为 ``.corrupted[.timestamp]``；
        2. 若 ``os.rename`` 抛 ``EXDEV`` 跨盘错误，回退到 ``os.replace``；
        3. 两种方式均失败则抛 RuntimeError，提示用户手动删除。

        Returns:
            sqlite3.Connection: 当前线程的数据库连接（已配置 row_factory + PRAGMA）。

        Raises:
            RuntimeError: 数据库文件损坏且自动重命名失败时抛出。
        """
        conn = getattr(self._thread_local, "connection", None)
        if conn is None:
            try:
                conn = sqlite3.connect(self._db_path, factory=_TimedConnection)
                conn.row_factory = sqlite3.Row
                self._install_slow_query_hooks(conn)
                self._apply_pragmas(conn)  # H-R3: 统一 PRAGMA
            except sqlite3.DatabaseError:
                logger.warning(f"数据库已损坏: {self._db_path}，尝试自动重建")
                # Close the failed connection if it was partially created
                if conn is not None:
                    with contextlib.suppress(Exception):
                        conn.close()
                # Rename corrupted file and create a fresh database
                corrupted_path = f"{self._db_path}.corrupted"
                rename_ok = False
                try:
                    if os.path.exists(self._db_path):
                        # Avoid overwriting existing .corrupted file
                        if os.path.exists(corrupted_path):
                            corrupted_path = f"{self._db_path}.corrupted.{int(time.time())}"
                        os.rename(self._db_path, corrupted_path)
                        logger.warning(f"已将损坏的数据库重命名为: {corrupted_path}")
                        rename_ok = True
                except OSError as e:
                    logger.error(f"os.rename 重命名损坏的数据库失败: {e}，尝试 os.replace")
                    # os.replace 不抛 EXDEV（跨盘），作为备选方案
                    try:
                        if os.path.exists(self._db_path):
                            os.replace(self._db_path, corrupted_path)
                            logger.warning(f"已通过 os.replace 将损坏数据库重命名为: {corrupted_path}")
                            rename_ok = True
                    except OSError as e2:
                        logger.error(f"os.replace 也失败: {e2}")
                if not rename_ok and os.path.exists(self._db_path):
                    # 两种方式都失败，提示用户手动处理
                    raise RuntimeError("无法处理损坏数据库，请手动删除 " + corrupted_path) from None
                # Create fresh connection with unified PRAGMAs (H-R3)
                conn = sqlite3.connect(self._db_path, factory=_TimedConnection)
                conn.row_factory = sqlite3.Row
                self._install_slow_query_hooks(conn)
                self._apply_pragmas(conn)
                # Re-run table and index creation for the fresh database
                self._ensure_table()
                self._ensure_indexes()
                self._ensure_fts()
                logger.info("数据库损坏后重建成功")
            # H-R3: 注册到全局 set 以支持 close_all()
            with self._connections_lock:
                self._all_connections.add(conn)
            self._thread_local.connection = conn
        return conn

    def _install_slow_query_hooks(self, conn: _TimedConnection) -> None:
        """向新连接注入慢查询阈值与回调（_TimedConnection 专用）。"""
        conn._slow_query_ms = self._slow_query_log_ms
        conn._on_slow_query = self._record_slow_query

    def _record_slow_query(self, elapsed_ms: float, sql: str) -> None:
        """慢查询回调：进程内累计计数并记录 WARNING（阈值见 history.slow_query_log_ms）。"""
        with self._slow_query_lock:
            self._slow_query_count += 1
        logger.warning(
            "[history_db] 慢查询 %.1fms >= %dms: %s",
            elapsed_ms,
            self._slow_query_log_ms,
            " ".join(sql.split())[:120],
        )

    @property
    def slow_query_count(self) -> int:
        """进程内累计慢查询条数（供 metrics 导出 tts_slow_queries_total）。"""
        return self._slow_query_count

    def close(self) -> None:
        """关闭当前线程持有的数据库连接（如果已打开）。

        关闭后从 _all_connections 集合中移除，防止连接泄漏。
        """
        conn = getattr(self._thread_local, "connection", None)
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.close()
            # H-R3: 从全局 set 移除已关闭的连接，避免泄漏
            with self._connections_lock:
                self._all_connections.discard(conn)
            self._thread_local.connection = None

    def close_all(self) -> None:
        """REFACTOR: [H-R3] 关闭所有线程的连接，修复连接泄漏。

        在应用 shutdown 时调用，清理所有线程本地连接。
        普通集合无法自动 GC 已关闭的连接，因此需要显式遍历关闭并清空。

        每个连接独立 try/except 包装：
        防止某一个连接已被用户代码提前 close（触发 ProgrammingError /
        InterfaceError）时，打断后续其他连接的关闭流程。
        """
        with self._connections_lock:
            for conn in list(self._all_connections):
                try:
                    conn.close()
                except (sqlite3.ProgrammingError, sqlite3.InterfaceError):
                    # 连接可能已被外部代码关闭，静默跳过
                    pass
                except Exception as e:
                    logger.debug(f"关闭连接时出现非预期异常: {e}")
            self._all_connections.clear()
        # 清理当前线程本地引用
        self._thread_local.connection = None
        logger.info("[history_db] 已关闭所有线程连接")

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """获取线程本地连接的事务上下文管理器（公共 API，等价于 _transaction）。

        使用方式::

            with db.connection() as conn:
                conn.execute("INSERT INTO ...")
                # 正常退出块时自动 commit

        事务语义：
        - **正常退出**（无异常）：在 yield 返回后立即 ``conn.commit()``，
          保证变更落盘（结合 synchronous=NORMAL + WAL，性能与一致性平衡）；
        - **异常退出**：捕获所有异常，执行 ``conn.rollback()`` 回滚，再将
          异常原样向上抛出，不会吞掉业务错误；
        - **finally**：不调用 ``conn.close()``，连接归还线程本地池继续复用；
          应用退出时统一由 ``close_all()`` 回收。

        Yields:
            当前线程的 ``sqlite3.Connection`` 实例（已配置 row_factory + PRAGMA）。
        """
        with self._transaction() as conn:
            yield conn

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """事务上下文管理器（内部使用），基于线程本地连接。

        正常退出块时自动 commit，异常时自动 rollback 并重新抛出。
        不关闭连接，连接归还线程本地池继续复用。

        Yields:
            sqlite3.Connection: 当前线程的数据库连接，用于事务内操作。
        """
        conn = self._get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    @staticmethod
    def _escape_like(text: str) -> str:
        """转义 LIKE 特殊字符（%, _, \\），避免意外通配符匹配。

        Args:
            text: 原始搜索文本。

        Returns:
            转义后的文本，可安全用于 LIKE ? ESCAPE '\\' 查询。
        """
        return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    @staticmethod
    def _build_fts_query(keyword: str) -> str:
        """[H-R6] 将用户关键词转为 FTS5 trigram 短语查询串（作为字面量子串）。

        将整个关键词包在双引号中作为一个 phrase，并将内部双引号双写转义，
        使 FTS5 把整串当作字面子串处理（避免 ``*`` / ``OR`` / ``NEAR`` 等 FTS5
        查询语法被意外解析）。trigram 分词器下该 phrase 等价于大小写不
        敏感的子串匹配（等价 LOWER(col) LIKE '%kw%'）。

        Args:
            keyword: 用户原始搜索关键词。

        Returns:
            可直接作为 ``MATCH ?`` 参数的 FTS5 查询字符串。
        """
        return '"' + keyword.replace('"', '""') + '"'

    def _can_use_fts(self, search_text: str | None) -> bool:
        """[H-R6] 判断当前搜索是否可走 FTS5 加速路径。

        仅当 FTS5 已启用且关键词长度 ≥ trigram 最小要求（3 个 Unicode
        字符）时返回 True；否则回退 LIKE（trigram 无法处理 1-2 字符子串）。

        Args:
            search_text: 搜索关键词（可为 None / 空）。

        Returns:
            可用 FTS 加速返回 True，否则 False。
        """
        return self._fts_enabled and isinstance(search_text, str) and len(search_text) >= _FTS_MIN_QUERY_CHARS

    def _build_filter_conditions(
        self,
        filters: dict[str, Any] | None = None,
        search_text: str | None = None,
        search_filename: bool = True,
    ) -> tuple[list[str], list[Any]]:
        """统一构建 WHERE 条件和参数列表，消除 query_records/count_records/query/count 重复。

        Args:
            filters: 结构化过滤字典（engine/persona_name/is_success/time_from/time_to）。
            search_text: 模糊搜索关键词（匹配 text_preview，可选匹配 filename）。
            search_filename: 搜索时是否同时匹配 filename 字段，默认 True。

        Returns:
            (conditions, params) 二元组：conditions 为 SQL 条件片段列表，params 为对应参数。
        """
        conditions: list[str] = []
        params: list[Any] = []

        if filters is not None:
            for key, value in filters.items():
                if key not in _ALLOWED_FILTER_KEYS:
                    logger.warning(
                        f"[history_db] 忽略未知 filter key: {key!r}，允许的 key 为 {sorted(_ALLOWED_FILTER_KEYS)}"
                    )
                    continue
                if value is None:
                    continue
                if key == "engine":
                    conditions.append("engine = ?")
                    params.append(value)
                elif key == "persona_name":
                    conditions.append("persona_name = ?")
                    params.append(value)
                elif key == "is_success":
                    conditions.append("is_success = ?")
                    params.append(1 if bool(value) else 0)
                elif key == "time_from":
                    conditions.append("created_timestamp >= ?")
                    params.append(float(value))
                elif key == "time_to":
                    conditions.append("created_timestamp <= ?")
                    params.append(float(value))

        if search_text:
            # [H-R6] 优先 FTS5 子查询（O(log n)），不可用时回退 LIKE 全表扫描。
            # 两者对 ≥3 字符关键词语义一致（大小写不敏感子串匹配）。
            # P1：PII 加密开启时 text_preview 为密文，仅按 filename 搜索（文本搜索不可用）。
            pii_encrypted = _get_pii_cipher() is not None
            if self._can_use_fts(search_text):
                fts_query = self._build_fts_query(search_text)
                if pii_encrypted:
                    fts_query = f"filename : {fts_query}"
                elif not search_filename:
                    # 仅匹配 text_preview 列：使用 FTS5 列过滤语法 ``col : phrase``
                    fts_query = f"text_preview : {fts_query}"
                conditions.append(f"id IN (SELECT rowid FROM {_FTS_TABLE} WHERE {_FTS_TABLE} MATCH ?)")  # nosec B608: 表名为模块常量 _FTS_TABLE，用户值经 ? 参数绑定
                params.append(fts_query)
            else:
                escaped = self._escape_like(search_text).lower()
                if pii_encrypted:
                    conditions.append("LOWER(filename) LIKE ? ESCAPE '\\'")
                    params.append(f"%{escaped}%")
                elif search_filename:
                    conditions.append("(LOWER(filename) LIKE ? ESCAPE '\\' OR LOWER(text_preview) LIKE ? ESCAPE '\\')")
                    params.extend([f"%{escaped}%", f"%{escaped}%"])
                else:
                    conditions.append("LOWER(text_preview) LIKE ? ESCAPE '\\'")
                    params.append(f"%{escaped}%")

        return conditions, params

    def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        """使用线程本地连接执行 SQL（适用于只读操作）。

        Args:
            sql: 要执行的 SQL 语句，使用 ? 占位符。
            params: SQL 参数元组，与占位符一一对应。

        Returns:
            sqlite3.Cursor: 执行后的游标对象，可用于 fetchone/fetchall。
        """
        conn = self._get_connection()
        return conn.execute(sql, params)
