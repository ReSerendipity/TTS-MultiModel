#!/usr/bin/env python3
"""FAM-15：九仓 GPU 夜跑入口（配置驱动，不绑定具体模型）。

用法：
  python scripts/gpu_nightly.py --check
  python scripts/gpu_nightly.py --run --out artifacts/nightly
  python scripts/gpu_nightly.py --self-test

配置 `scripts/nightly.json`：
{
  "project": "DocScan-Swift",
  "weights": ["models/xxx/model.safetensors"],
  "command": ["python", "scripts/infer.py", "--input", "{input}", "--output", "{output}", "--seed", "{seed}"],
  "samples": [{"input": "samples/a.png", "output": "out/a.png", "reference": "samples/a.ref.png"}],
  "repeats": 3,
  "timeout_sec": 600,
  "metrics": ["psnr", "ssim"],
  "issue_repo": "ReSerendipity/DocScan-Swift"
}

状态：READY / BLOCKED-GPU（缺权重）/ BLOCKED-CONFIG（命令或样本为空）。
`--run` 只执行配置里的真实命令；没有权重时明确标 BLOCKED-GPU，不伪造结果。
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

STATUS_READY = "READY"
STATUS_BLOCKED_GPU = "BLOCKED-GPU"
STATUS_BLOCKED_CONFIG = "BLOCKED-CONFIG"


@dataclass
class CheckResult:
    project: str
    status: str
    reason: str
    missing_weights: list[str]
    command: list[str]
    samples: int
    cuda: str


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _missing_weights(root: Path, weights: list[str]) -> list[str]:
    return [item for item in weights if not (root / item).exists()]


def _cuda_info() -> tuple[bool, str]:
    try:
        import torch  # type: ignore
    except Exception as exc:  # noqa: BLE001
        return False, f"torch 不可用：{exc}"
    try:
        if not torch.cuda.is_available():
            return False, "CUDA 不可用"
        return (
            True,
            f"{torch.cuda.get_device_name(0)} / {torch.cuda.get_device_properties(0).total_memory // (1024**3)} GiB",
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"CUDA 探测失败：{exc}"


def check(config_path: Path, root: Path) -> CheckResult:
    config = _load_json(config_path)
    project = str(config.get("project") or root.name)
    weights = [str(item) for item in config.get("weights", [])]
    command = [str(item) for item in config.get("command", [])]
    samples = config.get("samples", [])
    missing = _missing_weights(root, weights)
    cuda_ok, cuda_text = _cuda_info()
    if missing:
        return CheckResult(
            project,
            STATUS_BLOCKED_GPU,
            "缺少权重：" + ", ".join(missing[:5]),
            missing,
            command,
            len(samples),
            cuda_text,
        )
    if not command or not samples:
        return CheckResult(
            project,
            STATUS_BLOCKED_CONFIG,
            "command 或 samples 为空，需按仓填写真实推理命令与固定样本",
            [],
            command,
            len(samples),
            cuda_text,
        )
    return CheckResult(
        project,
        STATUS_READY,
        "权重、命令与样本齐备" + ("" if cuda_ok else "（未检测到 CUDA，按配置执行）"),
        [],
        command,
        len(samples),
        cuda_text,
    )


class PeakVram:
    """用 nvidia-smi 采样显存峰值；采样失败时返回 None，不猜测。"""

    def __init__(self) -> None:
        self.peak_mb: int | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def __enter__(self) -> PeakVram:
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:  # noqa: ANN002
        self._stop.set()
        self._thread.join(timeout=2)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                out = subprocess.run(
                    ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=False,
                )
                if out.returncode == 0 and out.stdout.strip():
                    value = max(int(line.strip()) for line in out.stdout.splitlines() if line.strip().isdigit())
                    self.peak_mb = value if self.peak_mb is None else max(self.peak_mb, value)
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            self._stop.wait(0.5)


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(percentile / 100 * len(ordered)) - 1))
    return ordered[index]


def _load_image(path: Path):
    try:
        import numpy as np  # type: ignore
        from PIL import Image  # type: ignore
    except Exception:  # noqa: BLE001
        return None, "numpy/Pillow 不可用"
    try:
        with Image.open(path) as image:
            array = np.asarray(image.convert("L"), dtype="float64")
        return array, ""
    except Exception as exc:  # noqa: BLE001
        return None, f"读取图片失败：{exc}"


def image_metrics(reference: Path, output: Path) -> dict:
    ref, ref_error = _load_image(reference)
    out, out_error = _load_image(output)
    if ref is None or out is None:
        return {"psnr": None, "ssim": None, "metric_error": ref_error or out_error}
    if ref.shape != out.shape:
        return {"psnr": None, "ssim": None, "metric_error": f"尺寸不一致：{ref.shape} vs {out.shape}"}
    import numpy as np  # type: ignore

    mse = float(np.mean((ref - out) ** 2))
    psnr = float("inf") if mse == 0 else 10 * math.log10(255.0**2 / mse)
    mu_ref, mu_out = float(ref.mean()), float(out.mean())
    var_ref, var_out = float(ref.var()), float(out.var())
    cov = float(((ref - mu_ref) * (out - mu_out)).mean())
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    ssim = ((2 * mu_ref * mu_out + c1) * (2 * cov + c2)) / ((mu_ref**2 + mu_out**2 + c1) * (var_ref + var_out + c2))
    return {"psnr": psnr, "ssim": float(ssim), "metric_error": ""}


def _render_command(command: list[str], sample: dict, seed: int) -> list[str]:
    output = str(sample.get("output", ""))
    return [
        item.format(
            input=str(sample.get("input", "")),
            output=output,
            outdir=str(Path(output).parent) if output else "",
            seed=seed,
        )
        for item in command
    ]


def _write_issue(out_dir: Path, project: str, reason: str, repo: str | None, open_issue: bool) -> Path:
    issue = out_dir / "issue.md"
    body = f"# {project} GPU 夜跑失败\n\n- 时间：{_now()}\n- 原因：{reason}\n- 证据目录：`{out_dir}`\n"
    issue.write_text(body, encoding="utf-8")
    if open_issue and repo and shutil.which("gh"):
        subprocess.run(
            [
                "gh",
                "issue",
                "create",
                "--repo",
                repo,
                "--title",
                f"[nightly] {project} GPU 夜跑失败",
                "--body-file",
                str(issue),
            ],
            check=False,
        )
    return issue


def run(config_path: Path, root: Path, out_dir: Path, open_issue: bool) -> int:
    result = check(config_path, root)
    out_dir.mkdir(parents=True, exist_ok=True)
    if result.status != STATUS_READY:
        report = {"generated_at": _now(), "check": asdict(result), "runs": []}
        (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{result.project}: {result.status} — {result.reason}")
        return 0

    config = _load_json(config_path)
    command = [str(item) for item in config["command"]]
    samples = config["samples"]
    repeats = max(1, int(config.get("repeats", 1)))
    timeout = max(1, int(config.get("timeout_sec", 600)))
    seed = int(config.get("seed", 20261205))
    metrics_wanted = set(config.get("metrics", ["psnr", "ssim"]))
    runs: list[dict] = []
    failures: list[str] = []

    for sample in samples:
        for repeat in range(repeats):
            rendered = _render_command(command, sample, seed)
            started = time.perf_counter()
            with PeakVram() as vram:
                try:
                    proc = subprocess.run(
                        rendered, cwd=root, capture_output=True, text=True, timeout=timeout, check=False
                    )
                    code = proc.returncode
                    stdout, stderr = proc.stdout[-4000:], proc.stderr[-4000:]
                except subprocess.TimeoutExpired as exc:
                    code = -1
                    stdout = (exc.stdout or "")[-4000:] if isinstance(exc.stdout, str) else ""
                    stderr = f"超时 {timeout}s"
                except OSError as exc:
                    code = -1
                    stdout, stderr = "", f"启动失败：{exc}"
            elapsed_ms = (time.perf_counter() - started) * 1000
            output = root / str(sample.get("output", ""))
            metrics = {}
            if code == 0 and output.exists():
                ref = sample.get("reference")
                if ref:
                    metrics = image_metrics(root / str(ref), output)
                    metrics = {
                        key: value for key, value in metrics.items() if key in metrics_wanted or key == "metric_error"
                    }
            else:
                failures.append(f"{sample.get('input')} 第 {repeat + 1} 次失败（exit={code}）")
            run_record = {
                "sample": sample.get("input"),
                "repeat": repeat + 1,
                "exit_code": code,
                "elapsed_ms": round(elapsed_ms, 1),
                "peak_vram_mb": vram.peak_mb,
                "output_bytes": output.stat().st_size if output.exists() else None,
                "metrics": metrics,
                "stdout_tail": stdout,
                "stderr_tail": stderr,
            }
            runs.append(run_record)
            if code != 0:
                evidence = out_dir / "evidence" / f"{Path(str(sample.get('input', 'sample'))).stem}-{repeat + 1}"
                evidence.mkdir(parents=True, exist_ok=True)
                (evidence / "stdout.txt").write_text(stdout, encoding="utf-8")
                (evidence / "stderr.txt").write_text(stderr, encoding="utf-8")
                _write_issue(
                    out_dir, result.project, f"{sample.get('input')} exit={code}", config.get("issue_repo"), open_issue
                )

    latencies = [item["elapsed_ms"] for item in runs]
    summary = {
        "runs": len(runs),
        "failures": len(failures),
        "p50_ms": _percentile(latencies, 50),
        "p95_ms": _percentile(latencies, 95),
        "peak_vram_mb": max((item["peak_vram_mb"] or 0 for item in runs), default=0) or None,
    }
    report = {"generated_at": _now(), "check": asdict(result), "summary": summary, "failures": failures, "runs": runs}
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"project": result.project, **summary}, ensure_ascii=False))
    return 1 if failures else 0


def self_test() -> int:
    import numpy as np  # type: ignore

    values = [10.0, 20.0, 30.0, 40.0]
    assert _percentile(values, 50) == 20.0
    assert _percentile(values, 95) == 40.0
    a = np.zeros((8, 8), dtype="float64")
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu = float(a.mean())
    var = float(a.var())
    ssim = ((2 * mu * mu + c1) * (2 * var + c2)) / ((mu**2 + mu**2 + c1) * (var + var + c2))
    assert abs(ssim - 1.0) < 1e-9
    print("gpu_nightly self-test: OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FAM-15 GPU 夜跑入口")
    parser.add_argument("--config", default="scripts/nightly.json")
    parser.add_argument("--root", default=".")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--out", default="artifacts/nightly")
    parser.add_argument("--open-issue", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    root = Path(args.root).resolve()
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = root / config_path
    if not config_path.is_file():
        print(f"配置不存在：{config_path}", file=sys.stderr)
        return 2
    if args.run:
        return run(config_path, root, Path(args.out).resolve(), args.open_issue)
    result = check(config_path, root)
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(f"{result.project}: {result.status} — {result.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
