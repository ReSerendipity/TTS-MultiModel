#!/usr/bin/env python3
"""TTS-07：流式 TTFB / 长文本稳定性 / 并发队列基准。

本脚本不加载模型；模型是否可用由目标服务决定。默认 ``--dry-run``，只写
``BLOCKED-GPU`` 报告，不发起任何生成请求。真实测量需先启动 TTS 服务：

    python scripts/bench_tts07.py --base-url http://127.0.0.1:8000

输出：
    reports/tts07-benchmark.json
    reports/tts07-benchmark.md
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_JSON = ROOT / "reports" / "tts07-benchmark.json"
OUT_MD = ROOT / "reports" / "tts07-benchmark.md"

SHORT_TEXT = "基准测试。"
LONG_TEXT = "这是一段用于长文本稳定性基准的测试文本，重复多次以覆盖分段、队列与流式回传路径。" * 8


def _opener() -> urllib.request.OpenerDirector:
    jar = CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def _csrf(opener: urllib.request.OpenerDirector, base_url: str) -> str:
    try:
        opener.open(base_url + "/api/model/status", timeout=10).read()
    except urllib.error.URLError:
        return ""
    for cookie in opener.handlers:
        jar = getattr(cookie, "cookiejar", None)
        if jar is None:
            continue
        for item in jar:
            if item.name == "csrf_token":
                return item.value
    return ""


def _one_request(base_url: str, text: str, timeout: float) -> dict:
    opener = _opener()
    token = _csrf(opener, base_url)
    data = urllib.parse.urlencode({"text": text}).encode()
    req = urllib.request.Request(
        base_url + "/api/generate/streaming_sse",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded", "X-CSRF-Token": token},
    )
    start = time.perf_counter()
    first_byte = None
    total_bytes = 0
    events = 0
    error = None
    try:
        with opener.open(req, timeout=timeout) as resp:
            while True:
                chunk = resp.read(4096)
                if not chunk:
                    break
                if first_byte is None:
                    first_byte = time.perf_counter()
                total_bytes += len(chunk)
                events += chunk.count(b"event:")
            status = resp.status
    except Exception as exc:  # noqa: BLE001 - 基准需记录而不是中断整批
        status = 0
        error = f"{type(exc).__name__}: {exc}"
    end = time.perf_counter()
    return {
        "status": status,
        "ttfb_s": round((first_byte - start), 4) if first_byte else None,
        "total_s": round(end - start, 4),
        "bytes": total_bytes,
        "events": events,
        "error": error,
    }


def _p(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * q)))
    return round(ordered[idx], 4)


def run(base_url: str, concurrency: int, timeout: float) -> dict:
    scenarios = []
    for name, text, requests in (
        ("stream-short", SHORT_TEXT, 1),
        ("long-text", LONG_TEXT, 1),
        ("concurrency", SHORT_TEXT, max(1, concurrency)),
    ):
        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
            results = list(pool.map(lambda _, text=text: _one_request(base_url, text, timeout), range(requests)))
        ttfb = [r["ttfb_s"] for r in results if r["ttfb_s"] is not None]
        total = [r["total_s"] for r in results if r["status"] == 200]
        scenarios.append(
            {
                "name": name,
                "requests": requests,
                "success": sum(1 for r in results if r["status"] == 200),
                "ttfb_p50_s": _p(ttfb, 0.5),
                "ttfb_p95_s": _p(ttfb, 0.95),
                "total_p50_s": _p(total, 0.5),
                "total_p95_s": _p(total, 0.95),
                "bytes": sum(r["bytes"] for r in results),
                "events": sum(r["events"] for r in results),
                "errors": [r["error"] for r in results if r["error"]],
            }
        )
    return {
        "schema_version": "tts07-benchmark/1",
        "status": "MEASURED",
        "measured": True,
        "base_url": base_url,
        "concurrency": concurrency,
        "scenarios": scenarios,
    }


def dry_run() -> dict:
    return {
        "schema_version": "tts07-benchmark/1",
        "status": "BLOCKED-GPU",
        "measured": False,
        "blocked_reason": "默认 dry-run：未启动服务、未加载权重、未触发真实推理",
        "scenarios": [
            {"name": "stream-short", "status": "NOT-RUN", "ttfb_p50_s": None, "ttfb_p95_s": None},
            {"name": "long-text", "status": "NOT-RUN", "ttfb_p50_s": None, "ttfb_p95_s": None},
            {"name": "concurrency", "status": "NOT-RUN", "ttfb_p50_s": None, "ttfb_p95_s": None},
        ],
    }


def render_md(report: dict) -> str:
    lines = [
        "# TTS-07 流式/长文本/并发电量基准",
        "",
        f"- 状态：`{report['status']}`",
        f"- 实测：`{report['measured']}`",
        f"- 原因：{report.get('blocked_reason') or report.get('base_url', '')}",
        "",
        "| 场景 | 请求数 | 成功 | TTFB p50 | TTFB p95 | 总耗时 p50 | 总耗时 p95 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for item in report["scenarios"]:
        lines.append(
            "| {name} | {requests} | {success} | {ttfb_p50_s} | {ttfb_p95_s} | {total_p50_s} | {total_p95_s} |".format(
                **{"requests": "-", "success": "-", "total_p50_s": "-", "total_p95_s": "-", **item}
            )
        )
    lines += [
        "",
        "## 运行方法",
        "",
        "```powershell",
        "python scripts/bench_tts07.py --base-url http://127.0.0.1:8000 --concurrency 2",
        "```",
        "",
        "真实测量需本地服务已加载引擎；无 GPU/未加载权重时脚本保持 `BLOCKED-GPU`，",
        "不伪造 TTFB 或 p50/p95。",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="")
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    report = dry_run() if args.dry_run or not args.base_url else run(args.base_url, args.concurrency, args.timeout)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(render_md(report), encoding="utf-8")
    print(f"wrote {OUT_JSON.relative_to(ROOT)} ({report['status']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
