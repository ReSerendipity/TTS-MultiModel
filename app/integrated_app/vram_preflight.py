"""TTS-05：LoRA/推理前的显存预检与可读失败原因。

不申请显存、不触发推理；只用 ``torch.cuda.mem_get_info`` 读取当前空闲量。
预算 = 模型权重 + LoRA 头 + 激活余量，低于阈值时抛出带修复建议的错误。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class VramBudget:
    free_gb: float
    required_gb: float
    total_gb: float

    def ok(self) -> bool:
        return self.free_gb >= self.required_gb


def read_vram() -> tuple[float, float] | None:
    try:
        import torch

        if not torch.cuda.is_available():
            return None
        free, total = torch.cuda.mem_get_info()
        return free / 1024**3, total / 1024**3
    except Exception:  # noqa: BLE001 - 无 CUDA/驱动异常统一视为不可读
        return None


def check_vram(required_gb: float, *, reserve_gb: float = 1.0) -> VramBudget:
    stats = read_vram()
    if stats is None:
        # CPU/ MPS 或驱动不可读：不阻断纯 CPU 引擎，但明确标记为 0 可用。
        return VramBudget(free_gb=0.0, required_gb=required_gb, total_gb=0.0)
    free, total = stats
    return VramBudget(free_gb=free, required_gb=required_gb + reserve_gb, total_gb=total)


def assert_vram(required_gb: float, *, reserve_gb: float = 1.0) -> VramBudget:
    budget = check_vram(required_gb, reserve_gb=reserve_gb)
    if budget.total_gb == 0.0:
        return budget
    if not budget.ok():
        raise MemoryError(
            f"显存不足：需要约 {budget.required_gb:.1f}GB（含 {reserve_gb:.1f}GB 余量），"
            f"当前仅 {budget.free_gb:.1f}GB 可用（总 {budget.total_gb:.1f}GB）。"
            "请先卸载其他推理引擎、降低 batch/分辨率，或改用 CPU 引擎。"
        )
    return budget
