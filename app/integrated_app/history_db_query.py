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


class HistoryQueryMixin:
    """记录查询、分页、keyset 与计数。"""

    # 组合属性：由其他 Mixin / 最终类提供，此处仅声明类型（annotation-only，运行期无效果）
    _build_filter_conditions: Any
    _build_fts_query: Any
    _can_use_fts: Any
    _escape_like: Any
    _execute: Any

    def get_records_by_ids(self, ids: list[int]) -> list[dict[str, Any]]:
        """REFACTOR: [S-R7] 公共方法 - 按 id 列表查询历史记录。

        B4: 遵循分层原则，替代 routes/audio.py 中直接调用私有 _execute 的做法。
        使用参数化查询（? 占位符）防止 SQL 注入。

        Args:
            ids: 记录 id 列表（整数）。

        Returns:
            匹配的记录字典列表，字段包含 id/filename/filepath 等。
            若 ids 为空或查询失败，返回空列表。
        """
        if not ids:
            return []
        # H-R5: 批量查询仍受 SQLITE_MAX_VARIABLE_NUMBER 限制，
        # 调用方（routes/audio.py）已通过 _MAX_BATCH_EXPORT_COUNT 限制单次数量
        placeholders = ",".join("?" * len(ids))
        sql = f"SELECT id, filename, filepath FROM generation_history WHERE id IN ({placeholders})"  # nosec B608: 占位符仅生成 ?，ids 全部参数绑定
        try:
            cursor = self._execute(sql, tuple(ids))
            return [_decrypt_record(dict(row)) for row in cursor.fetchall()]
        except Exception as e:
            logger.error(f"[history_db] 按 id 查询历史记录失败: {e}", exc_info=True)
            return []

    def get_paginated_records(
        self,
        limit: int = 20,
        offset: int = 0,
        search_keyword: str = "",
        time_filter: str = "all",
        duration_filter: str = "all",
        include_hidden: bool = False,
        include_missing: bool = False,
    ) -> dict[str, Any]:
        """获取分页历史记录，支持关键词搜索和时间/时长过滤。

        Args:
            limit: 单页返回记录数上限（1~1000，超出自动修正为 20）。
            offset: 跳过前 N 条记录（用于分页，<0 自动修正为 0）。
            search_keyword: 搜索关键词，匹配文件名和文本预览（LIKE 模糊匹配，自动转义特殊字符）。
            time_filter: 时间过滤，可选值："all"（全部）、"today"（今天）、"week"（本周）、"month"（本月）。
            duration_filter: 时长过滤，可选值："all"（全部）、"lt5"（<5秒）、"5to10"（5~10秒）、"gt10"（>10秒）。
            include_hidden: 是否包含已隐藏记录，默认 False。
            include_missing: 是否包含文件缺失记录，默认 False。

        Returns:
            dict[str, Any]: 包含四个键的字典：
                - items (list[dict]): 当前页记录列表
                - total (int): 满足条件的总记录数
                - loaded (int): 已加载到的位置（offset + len(items)）
                - hasMore (bool): 是否还有下一页
        """
        # REFACTOR: [D4-1] 校验 limit/offset 上限，防止 OOM
        if limit <= 0 or limit > 1000:
            limit = 20
        if offset < 0:
            offset = 0

        conditions: list[str] = []
        params: list[Any] = []

        if not include_hidden:
            conditions.append("hidden = 0")

        if not include_missing:
            conditions.append("file_missing = 0")

        if search_keyword:
            # [H-R6] 与 _build_filter_conditions 一致：优先 FTS5，不可用时回退 LIKE。
            # P1：PII 加密开启时 text_preview 为密文，仅按 filename 搜索。
            pii_encrypted = _get_pii_cipher() is not None
            if self._can_use_fts(search_keyword):
                fts_q = self._build_fts_query(search_keyword)
                if pii_encrypted:
                    fts_q = f"filename : {fts_q}"
                conditions.append(f"id IN (SELECT rowid FROM {_FTS_TABLE} WHERE {_FTS_TABLE} MATCH ?)")  # nosec B608
                params.append(fts_q)
            else:
                kw_lower = self._escape_like(search_keyword).lower()
                if pii_encrypted:
                    conditions.append("LOWER(filename) LIKE ? ESCAPE '\\'")
                    params.append(f"%{kw_lower}%")
                else:
                    conditions.append("(LOWER(filename) LIKE ? ESCAPE '\\' OR LOWER(text_preview) LIKE ? ESCAPE '\\')")
                    params.extend([f"%{kw_lower}%", f"%{kw_lower}%"])

        # Time filter based on created_timestamp
        now = time.time()
        if time_filter == "today":
            conditions.append("created_timestamp > ?")
            params.append(now - _SECONDS_PER_DAY)
        elif time_filter == "week":
            conditions.append("created_timestamp > ?")
            params.append(now - _SECONDS_PER_WEEK)
        elif time_filter == "month":
            conditions.append("created_timestamp > ?")
            params.append(now - _SECONDS_PER_MONTH)

        # Duration filter based on duration_seconds
        if duration_filter == "lt5":
            conditions.append("duration_seconds < 5")
        elif duration_filter == "5to10":
            conditions.append("duration_seconds >= 5 AND duration_seconds < 10")
        elif duration_filter == "gt10":
            conditions.append("duration_seconds >= 10")

        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""

        # Get total count
        cursor = self._execute(f"SELECT COUNT(*) as count FROM generation_history {where_clause}", tuple(params))  # nosec B608: where 子句由硬编码字面量拼接，值全部参数绑定
        total = cursor.fetchone()["count"]

        # Get paginated records
        cursor = self._execute(
            f"SELECT * FROM generation_history "  # nosec B608: where 子句由硬编码字面量拼接，值全部参数绑定
            f"{where_clause} "
            f"ORDER BY created_timestamp DESC "
            f"LIMIT ? OFFSET ?",
            (*params, limit, offset),
        )

        items = [_decrypt_record(dict(row)) for row in cursor.fetchall()]
        loaded = offset + len(items)
        has_more = loaded < total

        return {
            "items": items,
            "total": total,
            "loaded": loaded,
            "hasMore": has_more,
        }

    def query_records(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict[str, Any] | None = None,
        order_by: str = "created_at DESC",
        search_text: str | None = None,
        include_hidden: bool = True,
        include_missing: bool = True,
    ) -> list[dict[str, Any]]:
        """使用 filters 字典过滤 + 分页查询历史记录。

        ``filters`` 字典结构（所有字段均可选）：
            - ``engine`` (str): 按引擎精确匹配，如 ``"voxcpm2"`` / ``"indextts2"``
            - ``persona_name`` (str): 按音色名精确匹配，None 代表未指定音色
            - ``is_success`` (bool): 是否仅查询成功/失败的生成
            - ``time_from`` (float): ``created_timestamp >= time_from``（Unix 秒）
            - ``time_to`` (float): ``created_timestamp <= time_to``（Unix 秒）

        SQL 注入防护：
        - filters 字典的 key 必须在 ``_ALLOWED_FILTER_KEYS`` 白名单内，未知
          key 会被 ``logger.warning`` 并忽略（不抛错，避免合法请求被阻断）；
        - 所有 filter 值均通过参数化查询 ``?`` 占位符传入，不做字符串拼接。

        ``order_by`` 白名单校验：
        防止调用方传入恶意列名（如 ``"1; DROP TABLE..."``）。非法值自动回退
        为 ``"created_at DESC"``。

        Args:
            offset: 跳过的记录数（用于分页），默认 0。
            limit: 单次返回的最大记录数，默认 50，上限 1000。
            filters: 过滤条件字典，见上。None 等价于空 dict（无条件）。
            order_by: ORDER BY 子句，必须在白名单内。
            search_text: 可选，模糊搜索关键词（同时匹配 filename 和 text_preview）。
            include_hidden: 是否包含已隐藏记录，默认 True。
            include_missing: 是否包含文件缺失记录，默认 True。

        Returns:
            满足条件的记录字典列表，按 ``order_by`` 排序，最多 ``limit`` 条。
        """
        if order_by not in _ALLOWED_ORDER_BY:
            order_by = "created_at DESC"

        if limit <= 0 or limit > 1000:
            limit = 50
        if offset < 0:
            offset = 0

        conditions, params = self._build_filter_conditions(filters=filters, search_text=search_text)

        if not include_hidden:
            conditions.append("hidden = 0")
        if not include_missing:
            conditions.append("file_missing = 0")

        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""

        cursor = self._execute(
            f"SELECT * FROM generation_history "  # nosec B608: where 子句由硬编码字面量拼接，order_by 经 _ALLOWED_ORDER_BY 白名单校验
            f"{where_clause} "
            f"ORDER BY {order_by} "
            f"LIMIT ? OFFSET ?",
            (*params, limit, offset),
        )
        return [dict(row) for row in cursor.fetchall()]

    def query_records_keyset(
        self,
        limit: int = 50,
        cursor_timestamp: float | None = None,
        cursor_id: int | None = None,
        filters: dict[str, Any] | None = None,
        search_text: str | None = None,
        include_hidden: bool = True,
        include_missing: bool = True,
    ) -> dict[str, Any]:
        """[H-R6] 基于游标（keyset / seek）的分页查询，避免深分页 O(offset) 扫描。

        Why keyset 而不是 LIMIT/OFFSET：
            ``LIMIT ? OFFSET ?`` 在大表上需扫描并丢弃前 ``offset`` 行，翻到
            第 N 页的代价随 N 线性增长（O(offset)）。keyset 分页用上一页
            末尾记录的 ``(created_timestamp, id)`` 作游标，直接通过
            ``idx_history_created_timestamp`` 定位起点，每页恒为 O(log n + limit)，
            与页码深度无关。适用于下拉无限滚动、SSE 增量加载场景。

        排序：固定为 ``created_timestamp DESC, id DESC``（id 作为同时间戳的
        稳定次序 tiebreaker，避免同秒多条记录分页遗漏/重复）。

        Args:
            limit: 单页返回最大记录数（1~1000，越界修正为 50）。
            cursor_timestamp: 上一页末条记录的 ``created_timestamp``；None 表示首页。
            cursor_id: 上一页末条记录的 ``id``；与 ``cursor_timestamp`` 配对使用。
            filters: 过滤条件字典（同 ``query_records``）。
            search_text: 可选模糊搜索关键词（同样优先走 FTS5）。
            include_hidden: 是否包含已隐藏记录，默认 True。
            include_missing: 是否包含文件缺失记录，默认 True。

        Returns:
            dict[str, Any]: 包含：
                - ``items`` (list[dict]): 当页记录（按 created_timestamp DESC, id DESC）
                - ``next_cursor`` (dict | None): 下一页游标；
                  无更多数据时为 None。
                - ``hasMore`` (bool): 是否还有下一页。
        """
        if limit <= 0 or limit > 1000:
            limit = 50

        conditions, params = self._build_filter_conditions(filters=filters, search_text=search_text)

        if not include_hidden:
            conditions.append("hidden = 0")
        if not include_missing:
            conditions.append("file_missing = 0")

        # keyset 游标条件：严格小于上一页末尾 (timestamp, id)
        if cursor_timestamp is not None and cursor_id is not None:
            conditions.append("(created_timestamp < ? OR (created_timestamp = ? AND id < ?))")
            params.extend([float(cursor_timestamp), float(cursor_timestamp), int(cursor_id)])

        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""

        # 多取一条用于判断 hasMore，不需额外 COUNT(*)
        cursor = self._execute(
            f"SELECT * FROM generation_history "  # nosec B608: where 子句由硬编码字面量拼接，值全部参数绑定
            f"{where_clause} "
            f"ORDER BY created_timestamp DESC, id DESC "
            f"LIMIT ?",
            (*params, limit + 1),
        )
        rows = [_decrypt_record(dict(row)) for row in cursor.fetchall()]

        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor: dict[str, Any] | None = None
        if has_more and items:
            last = items[-1]
            next_cursor = {
                "timestamp": last.get("created_timestamp"),
                "id": last.get("id"),
            }

        return {
            "items": items,
            "next_cursor": next_cursor,
            "hasMore": has_more,
        }

    def count_records(
        self,
        filters: dict[str, Any] | None = None,
        search_text: str | None = None,
        include_hidden: bool = True,
        include_missing: bool = True,
    ) -> int:
        """使用 filters 字典统计满足条件的记录总数。

        支持的 filter 字段与 ``query_records`` 完全一致：
        engine / persona_name / is_success / time_from / time_to，可选 search_text。
        未知 key 会被 warning 后忽略，所有值均走参数化查询占位符。

        Args:
            filters: 过滤条件字典，None 等价于空 dict（统计全部）。
            search_text: 可选，模糊搜索关键词。
            include_hidden: 是否包含已隐藏记录，默认 True。
            include_missing: 是否包含文件缺失记录，默认 True。

        Returns:
            满足条件的记录数量（整数）。
        """
        conditions, params = self._build_filter_conditions(filters=filters, search_text=search_text)

        if not include_hidden:
            conditions.append("hidden = 0")
        if not include_missing:
            conditions.append("file_missing = 0")

        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""

        cursor = self._execute(
            f"SELECT COUNT(*) as count FROM generation_history {where_clause}",  # nosec B608: where 子句由硬编码字面量拼接，值全部参数绑定
            tuple(params),
        )
        return cursor.fetchone()["count"]

    def query(
        self,
        limit: int = 50,
        offset: int = 0,
        engine: str | None = None,
        persona_name: str | None = None,
        search_text: str | None = None,
        order_by: str = "created_at DESC",
    ) -> list[dict[str, Any]]:
        """查询生成历史记录（旧版兼容接口），支持过滤器和分页。

        内部委托给 ``query_records()``，保持向后兼容。

        Args:
            limit: 单次返回最大记录数（1~1000，超出自动修正为 50）。
            offset: 跳过前 N 条记录（<0 自动修正为 0）。
            engine: 按引擎名精确过滤，None 不过滤。
            persona_name: 按音色名精确过滤，None 不过滤。
            search_text: 文本预览模糊搜索关键词（自动转义 LIKE 特殊字符）。
            order_by: ORDER BY 子句，必须在白名单内（防 SQL 注入）。

        Returns:
            list[dict[str, Any]]: 满足条件的记录字典列表，按 order_by 排序。
        """
        filters: dict[str, Any] = {}
        if engine is not None:
            filters["engine"] = engine
        if persona_name is not None:
            filters["persona_name"] = persona_name

        return self.query_records(
            offset=offset,
            limit=limit,
            filters=filters if filters else None,
            order_by=order_by,
            search_text=search_text,
            include_hidden=True,
            include_missing=True,
        )

    def count(
        self,
        engine: str | None = None,
        persona_name: str | None = None,
        search_text: str | None = None,
    ) -> int:
        """统计满足过滤条件的记录数量（旧版兼容接口）。

        内部委托给 ``count_records()``，保持向后兼容。

        Args:
            engine: 按引擎名精确过滤，None 不过滤。
            persona_name: 按音色名精确过滤，None 不过滤。
            search_text: 文本预览模糊搜索关键词（自动转义 LIKE 特殊字符）。

        Returns:
            int: 满足条件的记录总数。
        """
        filters: dict[str, Any] = {}
        if engine is not None:
            filters["engine"] = engine
        if persona_name is not None:
            filters["persona_name"] = persona_name

        return self.count_records(
            filters=filters if filters else None,
            search_text=search_text,
            include_hidden=True,
            include_missing=True,
        )
