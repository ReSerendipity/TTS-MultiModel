"""通用 UI/文件 工具函数模块。

提供三个能力域的辅助功能：
1. 临时文件清理（cleanup_temp_files）：匹配多种临时文件模式，
   在 routes 启动/关闭流程和生成上下文中调用，保障临时目录整洁。
2. 剧本角色颜色映射（get_role_color）：为剧本工坊 script.py 中的多角色对话
   分配一致的颜色主题，返回 (color_key, css_hex) 二元组。
3. 文本标签包装（add_tag）：为剧本文本添加 [说话人] 或 [uv_break] 等控制标签，
   同样由 script.py 剧本工坊调用。
4. 上传参考音频 ID（new_upload_id / is_upload_id / resolve_uploaded_audio_id）：
   对外只暴露不可枚举的 ID，由服务端在 outputs/uploads/ 内唯一映射实际路径。
"""

import contextlib
import glob
import logging
import os
import re
import secrets
import shutil
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path

from .config import _ROLE_COLOR_MAP, SAVE_DIR

logger = logging.getLogger("tts_multimodel")

# 临时文件模式（SAVE_DIR 目录下）
_TEMP_GLOB_PATTERNS: tuple[str, ...] = (
    "temp_*.wav",
    "temp_*.mp3",
    "temp_*.ogg",
    "temp_*.flac",
    "indextts2_*.wav",
    "*.wav.tmp",
    "*_ref.wav",
    "*_denoised.wav",
    "*_full.wav",
    "*_seg.wav",
    ".tmp_*.json",
    ".tmp_config_*.yaml",
)

# 系统临时目录中需要清理的文件前缀（超过1小时未修改的）
_SYSTEM_TEMP_PREFIXES: tuple[str, ...] = (
    "tmp",  # mkstemp 默认前缀
    "indextts2_",
)

# 临时文件最大年龄（秒）：1 小时
_MAX_TEMP_AGE_SECONDS: int = 3600

# 对外上传 ID 仅使用小写 hex；完整匹配拒绝路径分隔符、空白和额外后缀。
_UPLOAD_ID_PATTERN = re.compile(r"upload_[0-9a-f]{32}")


def new_upload_id() -> str:
    """生成不可预测的上传 ID：``upload_`` 前缀 + 16 字节随机数的 32 位 hex。"""
    return f"upload_{secrets.token_hex(16)}"


def is_upload_id(value: object) -> bool:
    """严格校验上传 ID 的完整格式，不接受路径或其他字符串。"""
    return isinstance(value, str) and _UPLOAD_ID_PATTERN.fullmatch(value) is not None


def resolve_uploaded_audio_id(upload_id: object) -> str | None:
    """在 ``outputs/uploads/`` 内唯一解析上传 ID，并执行 realpath 目录约束。

    只匹配 ``{upload_id}.{ext}`` 形式的普通文件。找不到、匹配多个文件、
    符号链接越界或文件系统异常时返回 None，绝不回退到其他目录。

    Args:
        upload_id: 待解析的上传 ID；非法输入直接返回 None。

    Returns:
        唯一匹配文件的绝对 realpath；无法安全解析时返回 None。
    """
    if not is_upload_id(upload_id):
        return None

    upload_dir = Path(SAVE_DIR) / "uploads"
    try:
        root = upload_dir.resolve()
        matches = [path for path in upload_dir.glob(f"{upload_id}.*") if path.is_file()]
        if len(matches) != 1:
            return None
        resolved = matches[0].resolve()
        resolved.relative_to(root)
        if not resolved.is_file():
            return None
        return str(resolved)
    except (OSError, RuntimeError, ValueError):
        return None


def cleanup_temp_files(files: Iterable[str] | None = None) -> int:
    """清理临时音频/配置文件。

    支持两种调用模式：
    1. 传入 ``files`` 可迭代对象：仅清理指定路径列表（生成上下文 finally 中
       清理本次请求产生的临时文件，精确无副作用）；
    2. 不传参数：清理 SAVE_DIR 和系统临时目录中匹配预定义模式的过期临时文件
       （启动/关闭时调用，批量清理历史遗留临时文件）。

    单文件删除时使用 ``contextlib.suppress(OSError)`` 容忍并发场景下
    被其他线程先删的竞态。清理失败仅记录 debug 日志，不重抛异常——
    临时文件清理是"尽力而为"的操作，主流程不应因个别文件清理失败而中断。

    Args:
        files: 可选，要删除的具体文件路径 iterable。None 表示执行全局模式清理。

    Returns:
        int: 实际成功删除的文件数量。
    """
    removed_count = 0

    # 模式 1：精确删除指定文件列表
    if files is not None:
        for f in files:
            if not f:
                continue
            with contextlib.suppress(OSError):
                if os.path.exists(f):
                    os.remove(f)
                    removed_count += 1
        return removed_count

    # 模式 2：全局模式清理（SAVE_DIR）
    now = time.time()
    try:
        for pattern in _TEMP_GLOB_PATTERNS:
            for f in glob.glob(os.path.join(SAVE_DIR, pattern)):
                try:
                    # 检查文件年龄，避免误删正在写入的文件
                    mtime = os.path.getmtime(f)
                    if now - mtime > _MAX_TEMP_AGE_SECONDS:
                        with contextlib.suppress(OSError):
                            os.remove(f)
                            removed_count += 1
                except OSError:
                    pass
    except OSError as e:
        logger.debug(f"清理 SAVE_DIR 临时文件失败（忽略）: {type(e).__name__}: {e}")

    # 模式 2 补充：清理系统临时目录中超过 1 小时的相关临时文件
    try:
        temp_dir = tempfile.gettempdir()
        for prefix in _SYSTEM_TEMP_PREFIXES:
            for f in glob.glob(os.path.join(temp_dir, f"{prefix}*")):
                try:
                    # 只清理 .wav/.tmp 等特定后缀，避免误删其他程序文件
                    if not (f.endswith(".wav") or f.endswith(".tmp") or ".tmp" in os.path.basename(f)):
                        continue
                    mtime = os.path.getmtime(f)
                    if now - mtime > _MAX_TEMP_AGE_SECONDS:
                        with contextlib.suppress(OSError):
                            os.remove(f)
                            removed_count += 1
                except OSError:
                    pass
    except OSError as e:
        logger.debug(f"清理系统临时目录失败（忽略）: {type(e).__name__}: {e}")

    if removed_count > 0:
        logger.debug(f"[cleanup_temp_files] 已清理 {removed_count} 个临时文件")
    return removed_count


def cleanup_expired_uploads(ttl_days: int = 30) -> int:
    """递归清理 outputs/uploads/ 中超期的上传参考音频。

    P1 安全整改：上传的参考音频可能含说话人语音生物特征，需设留存 TTL。
    使用 os.walk 递归扫描子目录（现有 cleanup_temp_files 的单层 glob 不覆盖
    outputs/uploads/ 下的子目录结构）。

    Args:
        ttl_days: 留存天数，超过此天数未修改的文件将被删除。0 表示不清理。

    Returns:
        实际删除的文件数量。
    """
    if ttl_days <= 0:
        return 0

    upload_dir = os.path.join(SAVE_DIR, "uploads")
    if not os.path.isdir(upload_dir):
        return 0

    now = time.time()
    cutoff = now - ttl_days * 86400
    removed_count = 0

    try:
        for root, _dirs, files in os.walk(upload_dir):
            for fname in files:
                fpath = os.path.join(root, fname)
                try:
                    mtime = os.path.getmtime(fpath)
                    if mtime < cutoff:
                        with contextlib.suppress(OSError):
                            os.remove(fpath)
                            removed_count += 1
                except OSError:
                    pass
    except OSError as e:
        logger.debug(f"清理过期上传文件失败（忽略）: {type(e).__name__}: {e}")

    if removed_count > 0:
        logger.info(f"[cleanup_expired_uploads] 已清理 {removed_count} 个超期上传文件（TTL={ttl_days}天）")
    return removed_count


# 系统临时目录下的训练会话临时产物前缀：
#   tts_multimodel_training_  训练状态 JSON（routes/training.py 写入）
#   tts_multimodel_train_     训练会话临时目录（会话级中间产物）
_TRAINING_TEMP_PREFIXES: tuple[str, ...] = (
    "tts_multimodel_training_",
    "tts_multimodel_train_",
)


def cleanup_expired_training_data(ttl_days: int = 90) -> int:
    """清理系统临时目录中超期的训练会话临时产物。

    P2-2 安全整改：``security.training_data_ttl_days`` 声明了训练会话临时数据的
    留存期限，但此前**无任何代码消费**该配置（属于「声明即生效的假安全感」，
    已被 ``scripts/check_config_refs.py`` 门禁标记）。本函数把该配置真正接线：

    - 训练**数据本体**由用户路径（``train_manifest`` / ``save_path``）引用，
      属于用户资产，不在此清理范围内；
    - 仅清理**会话临时产物**：系统临时目录下的训练状态 JSON 与会话临时目录，
      避免长期运行后残留（与 ``cleanup_expired_uploads`` 同族的留存治理）。

    Args:
        ttl_days: 留存天数，超过此天数未修改的条目将被删除。0 表示不清理。

    Returns:
        int: 实际删除的文件/目录条目数量。
    """
    if ttl_days <= 0:
        return 0

    temp_dir = tempfile.gettempdir()
    cutoff = time.time() - ttl_days * 86400
    removed_count = 0

    for prefix in _TRAINING_TEMP_PREFIXES:
        for entry in glob.glob(os.path.join(temp_dir, f"{prefix}*")):
            try:
                if os.path.getmtime(entry) >= cutoff:
                    continue
                with contextlib.suppress(OSError):
                    if os.path.isdir(entry):
                        shutil.rmtree(entry)
                    else:
                        os.remove(entry)
                    removed_count += 1
            except OSError:
                pass

    if removed_count > 0:
        logger.info(
            f"[cleanup_expired_training_data] 已清理 {removed_count} 个超期训练会话临时产物（TTL={ttl_days}天）"
        )
    return removed_count


def get_role_color(role_name: str) -> tuple[str, str]:
    """获取角色对应的颜色标识。

    先对 role_name 执行 strip("[]）") 去除剧本方括号，再在
    _ROLE_COLOR_MAP 中查找。未命中时返回默认蓝色。

    Args:
        role_name: 角色名称字符串，可能包含剧本格式的方括号。

    Returns:
        tuple[str, str]: (color_key, css_hex) 二元组，
        例如 ("blue", "#3B82F6")。
    """
    try:
        clean_name = role_name.strip("[]）")
        return _ROLE_COLOR_MAP.get(clean_name, ("blue", "#3B82F6"))
    except AttributeError:
        return ("blue", "#3B82F6")


def add_tag(text: str, tag: str, is_speaker: bool = True) -> str:
    """在文本中添加角色标签。

    Args:
        text: 原始文本内容。
        tag: 标签名称；若为空或 "(暂无音色)" 则不包装，直接返回原文本。
        is_speaker: 是否为说话人标签。True 时标签前加换行前缀，避免
            [说话人] 与上一行尾字视觉粘连；False（如 [uv_break] 控制
            标签）时不加换行，确保紧贴文字生效。

    Returns:
        str: 包装标签后的文本。
    """
    # 用户对象可能实现了一个会抛 TypeError/ValueError/AttributeError 的
    # __str__；这里作为 UI 包装函数走"能转就转，不能转就放过"，
    # 后续 rstrip 分支再兜底做二次 str()（下方 AttributeError 分支同样处理）。
    # 禁止裸 except，避免把 MemoryError / KeyboardInterrupt / SystemExit 吃掉。
    with contextlib.suppress(TypeError, ValueError, AttributeError):
        text = str(text)

    if not tag or tag == "(暂无音色)":
        return text

    # is_speaker 语义差异：说话人标签是视觉换行分隔符，需要换行分隔；
    # 非 speaker 标签（如 [uv_break] 控制标签）需要紧贴文字生效，因此不加换行。
    prefix = "\n" if text.strip() and is_speaker else ""

    try:
        stripped_text = text.rstrip()
    except AttributeError:
        stripped_text = str(text).rstrip()

    result = f"{stripped_text}{prefix}[{tag}] "
    return result
