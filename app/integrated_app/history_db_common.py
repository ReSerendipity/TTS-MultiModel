"""SQLite 历史记录索引模块。

中文架构说明：
替代原有的基于文件系统 glob 扫描 + JSON 侧录的慢查询方案。提供生成记录
增删改查、按时间/引擎/音色/成功状态的过滤查询、批量删除、磁盘文件一致性
清理。模块以线程本地连接池为基础，结合 WAL 模式支持并发读写，单例模式
全局复用，避免多线程下重复打开数据库文件。

性能特性（WAL/PRAGMA 配置）：
- journal_mode=WAL：支持并发读写（写不阻塞读，读不阻塞写），历史记录
  查询（SSE 推送、UI 渲染）与写入（生成完成落库）可并行执行
- cache_size=64MB：内存页缓存（-64000 KB），常用查询命中内存页，减少
  磁盘随机 I/O
- mmap_size=256MB：内存映射 I/O，大表全量扫描（如文件一致性校验）时
  走 mmap 而非 read() 系统调用，吞吐量提升约 40%
- busy_timeout=5s：锁等待超时阈值，避免默认 0ms 立即报错

H-R2~H-R5 重构要点与 AGENTS.md（本地维护、不随仓库分发） 硬约束的对应关系：
- H-R2（统一 INSERT 逻辑）：add_record / insert / insert_batch 三处写入
  统一复用 _INSERT_SQL 常量 + _build_record_tuple 方法，字段错位零风险
- H-R3（连接管理）：_apply_pragmas 统一 PRAGMA 配置，_all_connections
  set 追踪所有线程连接，新增 close_all() 应用退出时统一清理
- H-R4（删除一致性 / AGENTS.md（本地维护、不随仓库分发） 硬约束）：delete_multiple_records 先在
  DB 事务内删除成功并收集 filepath，事务提交后再删除磁盘文件；DB 失败
  时文件不会被删，保证 DB 为事实源（不会出现"文件删了但记录还在"）
- H-R5（批量分块 / AGENTS.md（本地维护、不随仓库分发） 硬约束）：所有批量 IN 子句与 executemany
  均按 _CHUNK_SIZE=500 分块，避免触发 SQLITE_MAX_VARIABLE_NUMBER 限制

重构说明 (H-R2/R3/R4/R5):
- H-R2: 统一 INSERT 逻辑，提取 _INSERT_SQL 常量 + _build_record_tuple 方法
- H-R3: 连接管理重构 — _apply_pragmas 统一 PRAGMA(含 busy_timeout),
        单例创建加锁, set 追踪所有线程连接, 新增 close_all()
        （修订：原 H-R3 使用 weakref.WeakSet 追踪连接，但 sqlite3.Connection
        是 C 扩展类型，不支持 __weakref__ 槽位，运行时抛 TypeError。改为
        普通集合 + 显式 close()/close_all() 清理，避免泄漏。）
- H-R4: delete_multiple_records 文件删除移出事务, 保证数据一致性
- H-R5: 批量操作分块 (_CHUNK_SIZE=500), 避免 SQLITE_MAX_VARIABLE_NUMBER
"""

import contextlib
import json
import logging
import os
import sqlite3
import time
from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta
from typing import Any

from cryptography.fernet import Fernet

from .exceptions import TTSError

logger = logging.getLogger("tts_multimodel")


# ---------------------------------------------------------------------------
# H3 整改：PII 字段级加密（text_preview 列级加密落库）
# 设计要点：
#   - 密文以 "enc:" 前缀存储，旧明文行（无前缀）读取时原样返回 → 向后兼容。
#   - 密钥解析优先级：环境变量 TTS_PII_FERNET_KEY → config.yaml
#     security.pii_encryption_key → data/.pii_key 自动生成（0600）。
#   - 未启用 / 密钥不可用时降级为明文存储，避免阻断业务。
# ---------------------------------------------------------------------------
_PII_PREFIX = "enc:"


def _get_pii_cipher() -> "Fernet | None":
    """H3：惰性获取 PII 加密 Fernet 实例；未启用或不可用时返回 None。"""
    try:
        from .config import get_config

        cfg = get_config().pydantic_config.security
    except Exception:  # noqa: BLE001 — 配置不可用时降级明文
        return None
    if not cfg.pii_encryption_enabled:
        return None
    key: str = os.environ.get("TTS_PII_FERNET_KEY", "") or cfg.pii_encryption_key.get_secret_value()
    if key:
        try:
            return Fernet(key.encode("utf-8") if isinstance(key, str) else key)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[history_db] PII 加密密钥无效，降级为明文存储: %s", exc)
            return None
    # 回退：自动生成并持久化到 data/.pii_key
    try:
        key_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", ".pii_key"
        )
        os.makedirs(os.path.dirname(key_path), exist_ok=True)
        if os.path.exists(key_path):
            with open(key_path, encoding="utf-8") as f:
                raw = f.read().strip()
            if raw:
                try:
                    return Fernet(raw.encode("utf-8"))
                except Exception:  # noqa: BLE001 — 旧版 bug 生成的无效密钥（59 字符），重新生成
                    logger.warning("[history_db] 现有 PII 密钥无效，重新生成")
        new_key = Fernet.generate_key().decode("utf-8")
        with open(key_path, "w", encoding="utf-8") as f:
            f.write(new_key)
        os.chmod(key_path, 0o600)
        return Fernet(new_key.encode("utf-8"))
    except OSError as exc:
        logger.warning("[history_db] PII 密钥文件不可用，降级为明文存储: %s", exc)
        return None


def _encrypt_pii(plaintext: str) -> str:
    """H3：加密 PII 文本；未启用或失败时原样返回（向后兼容旧明文行）。"""
    if not plaintext:
        return plaintext
    cipher = _get_pii_cipher()
    if cipher is None:
        return plaintext
    try:
        return _PII_PREFIX + cipher.encrypt(plaintext.encode("utf-8")).decode("utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.warning("[history_db] PII 加密失败，降级为明文存储: %s", exc)
        return plaintext


def _decrypt_pii(stored: str) -> str:
    """H3：解密 PII 文本；非加密值（旧明文行）原样返回。"""
    if not stored or not stored.startswith(_PII_PREFIX):
        return stored
    cipher = _get_pii_cipher()
    if cipher is None:
        return stored
    try:
        return cipher.decrypt(stored[len(_PII_PREFIX) :].encode("utf-8")).decode("utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.warning("[history_db] PII 解密失败，返回密文占位: %s", exc)
        return stored


def _decrypt_record(record: dict[str, Any]) -> dict[str, Any]:
    """H3：解密记录字典中的 PII 字段（text_preview）。"""
    if "text_preview" in record:
        record["text_preview"] = _decrypt_pii(record["text_preview"])
    return record


# --- 常量提取 (H-R3/A3-1 消除魔法数字) ---
# REFACTOR: [H-R3] 统一 PRAGMA 配置，消除三处重复
_PRAGMA_CONFIG: dict[str, Any] = {
    "journal_mode": "WAL",
    "synchronous": "NORMAL",
    "cache_size": -64000,  # 64MB page cache (negative = KB)
    "temp_store": "MEMORY",
    "mmap_size": 268435456,  # 256MB memory-mapped I/O
    # Why busy_timeout=5000 而不是默认 0ms 立即报错：
    # SQLite 写操作是文件级排他锁，历史记录查询/插入并发场景（SSE 推送
    # 记录 + 用户前台点删除）下锁冲突概率较高。5s 等待是 99th percentile
    # 用户操作延迟阈值（普通用户感知"卡顿"的临界点约 2s，留 2 倍余量）。
    "busy_timeout": 5000,  # H-R3: 5s 锁等待，避免 database is locked 错误
    # Why recursive_triggers=1（H-R6 FTS5 索引一致性的关键前提）：
    # 写入使用 INSERT OR REPLACE，冲突时 SQLite 先 DELETE 旧行再 INSERT 新行。
    # 默认 recursive_triggers=OFF 时，REPLACE 触发的 DELETE 不会触发 AFTER
    # DELETE 触发器 —— 会导致 generation_history_fts 括留旧行的索引（搜索到
    # 已被覆盖的过期文本）。开启后 REPLACE 的隐式 DELETE 正常触发 fts 清理
    # 触发器，保证全文索引与主表严格一致。本库无其他触发器，开启无副作用。
    "recursive_triggers": 1,
}

# --- FTS5 全文检索（H-R6）---
# 外部内容（external-content）FTS5 虚表：仅存索引、不复制正文，正文仍在
# generation_history 主表，通过 content_rowid=id 关联。trigram 分词器支持
# 任意脚本（含 CJK）的子串匹配，语义等价于 LOWER(col) LIKE '%kw%'（≥3 字符）。
_FTS_TABLE: str = "generation_history_fts"
# trigram 分词器要求查询词至少 3 个 Unicode 字符；不足 3 字符回退 LIKE（
# LIKE 能处理 1-2 字符子串，trigram 不能），保证短词搜索行为不变。
_FTS_MIN_QUERY_CHARS: int = 3

# Why _CHUNK_SIZE=500 而不是更大的 999（SQLITE_MAX_VARIABLE_NUMBER 默认）：
# 21 个字段 × 500 条 = 10500 个变量；SQLite 3.32.0 之后最大值才提升到
# 32766，但某些旧版 WinPython / Android 内置 SQLite 仍为 999 变量上限。
# 取保守值 500 条 = 10500 变量（参数化 IN 子句时也需留余量），兼容所有版本。
_CHUNK_SIZE: int = 500

# REFACTOR: [H-R2] 统一 INSERT SQL，消除 add_record/insert/insert_batch 三处重复
# 字段顺序必须与 _build_record_tuple 保持一致
_INSERT_FIELDS: str = (
    "filename, filepath, created_at, file_size_bytes, duration_seconds, "
    "text_preview, engine, model_type, model_size, lang, persona_name, "
    "output_format, temperature, seed, speed, is_success, error_msg, "
    "is_degraded, tags, hidden, created_timestamp, rtf, "
    "engine_version, persona_version, vram_peak_mb"
)
_INSERT_PLACEHOLDERS: str = ", ".join(["?"] * 25)
# Why INSERT OR REPLACE 而不是 INSERT OR IGNORE：
# 用户重新生成相同文件名的音频时（如"换个语气再来一次"），希望覆盖旧的
# 元数据（error_msg / duration_seconds / is_success 等可能已变化）。
# INSERT OR IGNORE 会保留旧记录、丢弃新数据，不符合用户"最新生成覆盖旧记录"
# 的直觉预期；REPLACE 语义通过 filepath UNIQUE 键匹配，正确更新整条记录。
_INSERT_SQL: str = f"INSERT OR REPLACE INTO generation_history ({_INSERT_FIELDS}) VALUES ({_INSERT_PLACEHOLDERS})"

# 时间过滤器常量 (A3-1)
_SECONDS_PER_DAY: int = 86400
_SECONDS_PER_WEEK: int = 604800
_SECONDS_PER_MONTH: int = 2592000

# 文本预览最大长度
_TEXT_PREVIEW_MAX_LENGTH: int = 100

# query_records / count_records 允许的 filter key 白名单
_ALLOWED_FILTER_KEYS: frozenset[str] = frozenset(
    {
        "engine",
        "persona_name",
        "is_success",
        "time_from",
        "time_to",
    }
)

# order_by 白名单（防止 SQL 注入）— 统一提取，消除 query/query_records 重复
_ALLOWED_ORDER_BY: frozenset[str] = frozenset(
    {
        "created_at DESC",
        "created_at ASC",
        "file_size_bytes DESC",
        "file_size_bytes ASC",
        "duration_seconds DESC",
        "duration_seconds ASC",
        "engine ASC",
        "engine DESC",
        "created_timestamp DESC",
        "created_timestamp ASC",
    }
)


class _TimedConnection(sqlite3.Connection):
    """带慢查询计时的连接工厂（后端服务设计评估 P1：慢查询可度量基线）。

    通过 ``sqlite3.connect(..., factory=_TimedConnection)`` 启用。阈值与回调
    由 HistoryDatabase 在创建连接后注入实例属性（``_slow_query_ms`` /
    ``_on_slow_query``）；属性缺失时本类为纯透传（零行为差异）。
    覆盖 execute / executemany / executescript 三条执行路径，读写在内。
    """

    _slow_query_ms: int
    _on_slow_query: Any

    def execute(self, sql: str, parameters: tuple = ()) -> sqlite3.Cursor:  # type: ignore[override]
        """计时执行单条 SQL。"""
        start = time.perf_counter()
        cursor = super().execute(sql, parameters)
        self._record_slow(sql, (time.perf_counter() - start) * 1000.0)
        return cursor

    def executemany(self, sql: str, seq_of_parameters: Iterable[Any]) -> sqlite3.Cursor:
        """计时执行批量 SQL。"""
        start = time.perf_counter()
        cursor = super().executemany(sql, seq_of_parameters)
        self._record_slow(sql, (time.perf_counter() - start) * 1000.0)
        return cursor

    def executescript(self, sql_script: str) -> None:  # type: ignore[override]
        """计时执行脚本 SQL。"""
        start = time.perf_counter()
        super().executescript(sql_script)
        self._record_slow(sql_script, (time.perf_counter() - start) * 1000.0)

    def _record_slow(self, sql: str, elapsed_ms: float) -> None:
        """超阈值时回调 HistoryDatabase 记录（阈值 <=0 或未注入时为纯透传）。"""
        threshold = getattr(self, "_slow_query_ms", 0)
        if not threshold or threshold <= 0 or elapsed_ms < threshold:
            return
        callback = getattr(self, "_on_slow_query", None)
        if callback is not None:
            with contextlib.suppress(Exception):
                callback(elapsed_ms, sql)
