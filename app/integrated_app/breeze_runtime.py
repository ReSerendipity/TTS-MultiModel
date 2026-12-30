# SPDX-FileCopyrightText: 2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""Breeze TTS 2 的依赖隔离桥接。

## 为什么需要它

Breeze 上游（breezeblue-ai/breeze-tts）把 transformers 固定在 **4.57.3**，
并要求 ``qwen-tts==0.1.1``。本项目全局锁 transformers 5.20.2（为其它引擎和
安全公告），此前用 ``tf5_compat`` 的七处兼容补丁在 5.x 上跑 Breeze。

**实测结论（2026-11-22，用户人工试听确认）**：5.x + 兼容层产出的中文/英文
音频**全部是噪音**；同一份权重在 4.57.3 + 官方 infer.py 下正常。数值证据：

==========================  ========  ========  =========
路径                        peak      rms       过零率/自相关
==========================  ========  ========  =========
纯官方 4.57.3               0.637     0.092     0.058 / 0.985
项目 5.x + tf5_compat       1.000     0.176     0.124 / 0.886（噪音）
隔离 venv 4.57.3 + 我们CLI  1.000*    0.100     0.062 / 0.987（正常）
==========================  ========  ========  =========
(* 仅 1 个削波样本，非整体削波)

## 方案

检测当前 transformers 主版本：

- **< 5**：原生 in-process 推理（上游原生支持，零偏差）。
- **>= 5**：把 Breeze 生成委托给**隔离 venv** 里的 CLI 子进程
  （该 venv 装 4.57.3 + qwen-tts），读回 JSON 结果与 WAV。

隔离 venv 路径优先级：

1. 环境变量 ``TTS_BREEZE_VENV``
2. 项目根 ``.venv-breeze``（开发态在项目目录，发布态在应用内部）

未配置时给出明确的创建指引（见 ``scripts/setup_breeze_venv.py``），
绝不静默退回 5.x 噪音路径。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

# 项目根 / app 目录（与 config.PROJECT_ROOT、cli.py 口径一致）
_APP_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _APP_DIR.parent.parent


def transformers_major() -> int:
    """当前进程的 transformers 主版本号。"""
    try:
        import transformers

        return int(transformers.__version__.split(".", 1)[0])
    except Exception:  # noqa: BLE001 - 未安装时按未知（高版本）处理，走隔离
        return 99


def breeze_venv_roots() -> list[Path]:
    """隔离 venv 候选根目录（按优先级）；仅环境变量与项目内路径。"""
    roots: list[Path] = []
    env = os.environ.get("TTS_BREEZE_VENV", "").strip()
    if env:
        roots.append(Path(env))
    roots.append(_PROJECT_ROOT / ".venv-breeze")
    return roots


def breeze_venv_python() -> Path | None:
    """返回隔离 venv 的解释器路径；不存在返回 None。"""
    for root in breeze_venv_roots():
        if sys.platform == "win32":
            exe = root / "Scripts" / "python.exe"
        else:
            exe = root / "bin" / "python"
        if exe.is_file():
            return exe
    return None


def setup_hint() -> str:
    """隔离环境缺失时的可行动指引。"""
    return (
        "Breeze TTS 2 需要 transformers 4.57.3，但本项目运行环境是 5.x；"
        "5.x 兼容层产物已确认是噪音。请创建隔离环境：\n"
        "  python scripts/setup_breeze_venv.py\n"
        "或设置 TTS_BREEZE_VENV 指向已装好 transformers==4.57.3 + qwen-tts==0.1.1 的 venv。"
    )


def should_delegate() -> bool:
    """是否应把 Breeze 生成委托给隔离 venv。"""
    return transformers_major() >= 5


_DIAGNOSTIC_CACHE: dict[str, Any] = {"at": 0.0, "value": None}
_DIAGNOSTIC_TTL_S = 60.0


def diagnose(*, timeout: float = 15.0, use_cache: bool = True) -> dict[str, Any]:
    """TTS-02：返回 Breeze 运行时的真实可用性与可行动诊断。

    只做解释器/依赖探测，不加载权重、不触发 GPU。结果缓存 60 秒，避免
    ``/api/engines`` 高频轮询时反复起子进程。``mode`` 为 ``in-process``
    （transformers < 5，原生推理）或 ``isolated-venv``（委托 4.57.3 CLI）。
    """
    import time

    now = time.monotonic()
    cached = _DIAGNOSTIC_CACHE.get("value")
    if use_cache and cached and now - float(_DIAGNOSTIC_CACHE.get("at", 0.0)) < _DIAGNOSTIC_TTL_S:
        return cached

    major = transformers_major()
    delegate = major >= 5
    python = breeze_venv_python()
    cli = _APP_DIR / "cli.py"
    result: dict[str, Any] = {
        "engine": "breeze-tts2",
        "mode": "isolated-venv" if delegate else "in-process",
        "transformers_major": major,
        "delegate": delegate,
        "venv_python": str(python) if python else None,
        "cli": str(cli),
        "ready": True,
        "detail": "",
        "hint": "",
    }

    if not delegate:
        result["detail"] = "当前 transformers < 5，Breeze 走进程内原生推理。"
    elif python is None:
        result.update(
            ready=False,
            detail="主进程 transformers >= 5，但未找到隔离 venv；Breeze 不可用。",
            hint=setup_hint(),
        )
    elif not cli.is_file():
        result.update(
            ready=False,
            detail=f"隔离 venv 存在，但 CLI 入口缺失: {cli}",
            hint="重新安装应用或设置正确的项目路径。",
        )
    else:
        probe = (
            "import json,transformers,qwen_tts;"
            "print(json.dumps({'transformers':transformers.__version__,"
            "'qwen_tts':getattr(qwen_tts,'__version__','unknown')}))"
        )
        try:
            completed = subprocess.run(
                [str(python), "-c", probe],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if completed.returncode == 0:
                info = json.loads((completed.stdout or "").strip().splitlines()[-1])
                result.update(
                    ready=True,
                    detail=(f"隔离 venv 可用：transformers={info.get('transformers')} qwen-tts={info.get('qwen_tts')}"),
                    dependency_versions=info,
                )
            else:
                tail = ((completed.stderr or completed.stdout or "")[-400:]).strip()
                result.update(
                    ready=False,
                    detail=f"隔离 venv 依赖探测失败（exit={completed.returncode}）：{tail}",
                    hint="按 scripts/setup_breeze_venv.py 重建环境（transformers==4.57.3、qwen-tts==0.1.1）。",
                )
        except subprocess.TimeoutExpired:
            result.update(
                ready=False,
                detail=f"隔离 venv 依赖探测超时（>{timeout:.0f}s）。",
                hint="检查磁盘/杀毒软件是否拖慢 Python 启动，或重新创建 venv。",
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            result.update(
                ready=False,
                detail=f"隔离 venv 依赖探测异常：{exc}",
                hint="检查 venv 解释器是否可执行、依赖是否完整。",
            )

    if use_cache:
        _DIAGNOSTIC_CACHE["at"] = now
        _DIAGNOSTIC_CACHE["value"] = result
    return result


def run_isolated_breeze(args: Any, mode: str) -> dict[str, Any] | None:
    """在隔离 venv 里执行 breeze-* 子命令，返回解析后的 JSON data。

    Args:
        args: 当前 CLI 的命名空间对象（含 text / control / seed / output 等）。
        mode: ``design`` / ``clone`` / ``direction``。

    Returns:
        成功时返回 JSON 的 ``data`` 字典（含 audio_path / duration / params）；
        失败时返回 ``{"error": ..., "error_code": ...}``；子进程自身异常返回 None
        （由调用方回落到普通错误路径）。

    Raises:
        不抛异常：所有失败都编码进返回值，便于上层统一转 Result。
    """
    python = breeze_venv_python()
    if python is None:
        return {"error": setup_hint(), "error_code": "NOT_READY"}

    cli = _APP_DIR / "cli.py"
    if not cli.is_file():
        return {"error": f"CLI 入口不存在: {cli}", "error_code": "NOT_READY"}

    cmd = [str(python), str(cli), "generate", f"breeze-{mode}", "--text", str(args.text)]
    control = getattr(args, "control", None) or ""
    reference = getattr(args, "reference_audio", None)
    ref_text = getattr(args, "ref_text", None)
    cfg = getattr(args, "cfg_scale", None)
    seed = getattr(args, "seed", None)
    output = getattr(args, "output", None)

    if control:
        cmd += ["--control", str(control)]
    if reference:
        cmd += ["--reference-audio", str(reference)]
    if ref_text:
        cmd += ["--ref-text", str(ref_text)]
    if cfg is not None:
        cmd += ["--cfg-scale", str(cfg)]
    if seed is not None:
        cmd += ["--seed", str(seed)]
    if output:
        # 统一转绝对路径：子进程 cwd=项目根，父进程 cwd 可能不同（如 app/），
        # 相对路径会在两处各解析一次，导致重复产物（outputs/ 与 app/outputs/）。
        cmd += ["--output", str(Path(output).expanduser().resolve())]
    # 关键：委托子进程必须 --no-remote（进程内直跑 4.57.3）。
    # 否则 venv CLI 会自动发现常驻服务并把请求 HTTP 弹回本服务——本服务再委托
    # venv……形成递归，表现为信号量互等 / 「系统繁忙（等待超时）」。
    # （2026-11-22 安装版实测踩坑：首跑 90s 废音频 + 后续全部等待超时。）
    cmd.append("--no-remote")
    cmd.append("--json")

    # P0-2 补偿控制：隔离 venv 钉 transformers 4.57.3（5.x 产物为噪音，见顶部实测），
    # 该版本存在若干与「远距离下载自定义生成代码 / 模型 pin 绕过」相关的公告。
    # Breeze 权重全部来自本地模型目录，故强制离线 + 禁止隐式 token，切断远端代码下载面。
    isolated_env = dict(os.environ)
    isolated_env["HF_HUB_OFFLINE"] = "1"
    isolated_env["TRANSFORMERS_OFFLINE"] = "1"
    isolated_env["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    try:
        completed = subprocess.run(
            cmd,
            cwd=str(_PROJECT_ROOT),
            env=isolated_env,
            capture_output=True,
            text=True,
            timeout=1800,  # 模型冷加载 + 长文本生成
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"error": "Breeze 隔离环境生成超时（>30 分钟）", "error_code": "TIMEOUT"}
    except OSError as exc:
        return {"error": f"无法启动 Breeze 隔离环境: {exc}", "error_code": "NOT_READY"}

    stdout = (completed.stdout or "").strip()
    # stdout 里 CLI 横幅在前，JSON 在最后一行（以 { 开头）
    payload: dict[str, Any] | None = None
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            break
    if payload is None:
        tail = (completed.stderr or "")[-500:] or stdout[-500:]
        return {
            "error": f"Breeze 隔离环境未返回 JSON（exit={completed.returncode}）: {tail}",
            "error_code": "INTERNAL_ERROR",
        }
    if not payload.get("ok"):
        return {
            "error": payload.get("error", "Breeze 隔离环境生成失败"),
            "error_code": payload.get("error_code", "BUSINESS_ERROR"),
        }
    return payload.get("data") or {}
