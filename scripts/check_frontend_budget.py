#!/usr/bin/env python3
"""前端体积/质量预算闸门（P2-10 固化）。

把《前端技术审查报告》里的统计口径固化成脚本，任一指标回退即失败：

    python scripts/check_frontend_budget.py            # 检查（CI / 本地）
    python scripts/check_frontend_budget.py --json     # 输出 JSON 指标
    python scripts/check_frontend_budget.py --update   # 用当前实测值重写预算基线

统计口径（与报告一致）：
  * css_bytes        —— app/integrated_app/static/css/*.css 合计字节
  * font_css_bytes   —— 生成型字体 CSS（fonts-*.css）合计字节
  * js_bytes         —— app/integrated_app/static/js/*.js 合计字节
  * css_important    —— CSS 中 !important 出现次数
  * dup_selectors    —— 跨文件重复出现的 CSS 选择器个数（重复定义即冲突风险）
  * breakpoints      —— @media 里 distinct 的宽度断点数量（断点爆炸 = 维护成本）
  * inline_onclick   —— 模板中内联 onclick=/onchange= 数量（CSP 收紧的阻塞项）
  * js_cjk_strings   —— JS 里硬编码中文行数（i18n 欠账，越少越好）
  * css_max_rules    —— 单个 CSS 文件规则数上限（防单文件膨胀）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app", "integrated_app")
CSS_DIR = os.path.join(APP, "static", "css")
JS_DIR = os.path.join(APP, "static", "js")
TPL_DIR = os.path.join(APP, "templates")
BUDGET_FILE = os.path.join(ROOT, "scripts", "frontend_budget.json")

# 默认预算：首次运行按实测值写入；--update 可刷新基线。
DEFAULT_BUDGET = {
    "css_bytes": 260_000,
    "font_css_bytes": 900_000,
    "js_bytes": 500_000,
    "css_important": 320,
    "dup_selectors": 260,
    "breakpoints": 12,
    "inline_onclick": 220,
    "js_cjk_strings": 260,
    "css_max_rules": 1_100,
}

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
LINE_COMMENT_RE = re.compile(r"^\s*//.*$", re.M)
MEDIA_RE = re.compile(r"@media[^{]*", re.I)
BREAKPOINT_RE = re.compile(r"(?:min|max)-width\s*:\s*(\d+)px", re.I)
SELECTOR_RE = re.compile(r"([^{}@;]+)\{")
INLINE_HANDLER_RE = re.compile(r"\son(?:click|change|input|submit|keydown|keyup)\s*=", re.I)
IMPORTANT_RE = re.compile(r"!important")


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _css_files() -> list[str]:
    if not os.path.isdir(CSS_DIR):
        return []
    return sorted(os.path.join(CSS_DIR, n) for n in os.listdir(CSS_DIR) if n.endswith(".css"))


def _js_files() -> list[str]:
    if not os.path.isdir(JS_DIR):
        return []
    return sorted(os.path.join(JS_DIR, n) for n in os.listdir(JS_DIR) if n.endswith(".js"))


def _tpl_files() -> list[str]:
    out: list[str] = []
    for base, _dirs, names in os.walk(TPL_DIR):
        out.extend(os.path.join(base, n) for n in names if n.endswith(".html"))
    return sorted(out)


def collect() -> dict:
    metrics = {k: 0 for k in DEFAULT_BUDGET}

    font_css = 0
    selectors: dict[str, int] = {}
    rules_per_file: dict[str, int] = {}
    breakpoints: set[str] = set()

    for path in _css_files():
        raw = _read(path)
        size = os.path.getsize(path)
        if os.path.basename(path).startswith("fonts"):
            font_css += size
        else:
            metrics["css_bytes"] += size
        metrics["css_important"] += len(IMPORTANT_RE.findall(raw))

        body = COMMENT_RE.sub("", raw)
        for media in MEDIA_RE.findall(body):
            for bp in BREAKPOINT_RE.findall(media):
                breakpoints.add(bp)
        # 统计选择器（去掉 @ 规则头，避免把 @font-face/@keyframes 当选择器）
        count = 0
        for sel in SELECTOR_RE.findall(body):
            sel = " ".join(sel.split())
            if not sel or sel.startswith("@") or sel.startswith("from") or sel.startswith("to"):
                continue
            count += 1
            selectors[sel] = selectors.get(sel, 0) + 1
        rules_per_file[os.path.basename(path)] = count

    metrics["font_css_bytes"] = font_css
    metrics["dup_selectors"] = sum(1 for n in selectors.values() if n > 1)
    metrics["breakpoints"] = len(breakpoints)
    metrics["css_max_rules"] = max(rules_per_file.values()) if rules_per_file else 0

    for path in _js_files():
        raw = _read(path)
        metrics["js_bytes"] += os.path.getsize(path)
        stripped = LINE_COMMENT_RE.sub("", COMMENT_RE.sub("", raw))
        metrics["js_cjk_strings"] += sum(1 for line in stripped.splitlines() if CJK_RE.search(line))

    for path in _tpl_files():
        metrics["inline_onclick"] += len(INLINE_HANDLER_RE.findall(_read(path)))

    return metrics


def load_budget() -> dict:
    if os.path.isfile(BUDGET_FILE):
        try:
            with open(BUDGET_FILE, encoding="utf-8") as fh:
                data = json.load(fh)
            merged = dict(DEFAULT_BUDGET)
            merged.update({k: v for k, v in data.items() if k in DEFAULT_BUDGET})
            return merged
        except (OSError, json.JSONDecodeError) as exc:
            print(f"WARN: 预算文件无法解析，回退默认值: {exc}", flush=True)
    return dict(DEFAULT_BUDGET)


def write_budget(metrics: dict) -> None:
    payload = {k: int(metrics.get(k, 0)) for k in DEFAULT_BUDGET}
    with open(BUDGET_FILE, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"已写入预算基线: {os.path.relpath(BUDGET_FILE, ROOT)}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="前端体积/质量预算检查")
    ap.add_argument("--json", action="store_true", help="只输出 JSON 指标")
    ap.add_argument("--update", action="store_true", help="用当前实测值重写预算基线")
    args = ap.parse_args()

    metrics = collect()
    if args.json:
        print(json.dumps(metrics, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.update:
        write_budget(metrics)
        return 0

    budget = load_budget()
    print("== 前端预算检查 ==", flush=True)
    over: list[str] = []
    for key in DEFAULT_BUDGET:
        cur = int(metrics.get(key, 0))
        limit = int(budget.get(key, 0))
        status = "OK"
        if cur > limit:
            status = f"FAIL (+{cur - limit})"
            over.append(f"{key}: {cur} > {limit}")
        print(f"  {status:<16} {key:<16} {cur:>9} / {limit:<9}", flush=True)

    if over:
        print("\nFAIL: 以下前端指标超出预算（回退了就修，确实要放宽用 --update 显式改基线）:", flush=True)
        for line in over:
            print(f"  - {line}", flush=True)
        return 1
    print("  OK: 全部前端指标在预算内", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
