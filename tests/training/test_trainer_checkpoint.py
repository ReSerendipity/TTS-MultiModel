"""CPU/offline regression tests for epoch-boundary checkpoint resume."""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import torch

from integrated_app.training import accelerator as accelerator_mod
from integrated_app.training import tracker as tracker_mod
from integrated_app.training.config import DatasetConfig, LoRAConfig, OptimizerConfig, TrainingConfig
from integrated_app.training.state import StateManager, TrainingState
from integrated_app.training.trainer import LoRATrainer


class ToyLoRAModel(torch.nn.Module):
    """Tiny deterministic model with one frozen base layer and two LoRA layers."""

    def __init__(self, seed: int = 7) -> None:
        super().__init__()
        self.base = torch.nn.Linear(2, 2, bias=False)
        self.lora_a = torch.nn.Linear(2, 2, bias=False)
        self.lora_b = torch.nn.Linear(2, 2, bias=False)
        self.base.requires_grad_(False)
        with torch.no_grad():
            self.base.weight.fill_(0.2)
            self.lora_a.weight.fill_(0.01 * seed)
            self.lora_b.weight.fill_(0.03)

    def forward(self, batch: torch.Tensor) -> torch.Tensor:
        return self.base(batch) + self.lora_b(self.lora_a(batch))


class ToyDataLoader:
    """Minimal iterable loader; no workers, network, audio, or GPU involved."""

    def __init__(self, batches: list[torch.Tensor]) -> None:
        self._batches = batches

    def __len__(self) -> int:
        return len(self._batches)

    def __iter__(self) -> Iterator[torch.Tensor]:
        return iter(self._batches)


class CPUAccelerator:
    """Test double that forbids accelerator device auto-selection."""

    def __init__(self, device: str = "auto", precision: str = "fp32", grad_accum_steps: int = 1) -> None:
        self.device = torch.device("cpu")
        self.precision = precision
        self.grad_accum_steps = grad_accum_steps

    def prepare(self, model: Any, optimizer: Any, train_loader: Any, scheduler: Any) -> tuple[Any, Any, Any, Any]:
        return model.to(self.device), optimizer, train_loader, scheduler

    def backward(self, loss: torch.Tensor) -> None:
        loss.backward()


class ToyTracker:
    """No-op tracker double; checkpoint tests do not need TensorBoard/SSE."""

    def __init__(self, output_dir: Path, total_epochs: int) -> None:
        self.output_dir = output_dir
        self.total_epochs = total_epochs

    def on_step_end(self, **kwargs: Any) -> None:
        pass

    def on_epoch_end(self, **kwargs: Any) -> None:
        pass

    def on_train_end(self, **kwargs: Any) -> None:
        pass


@pytest.fixture(autouse=True)
def force_cpu(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make accidental CUDA/MPS use fail closed in this test module."""
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    monkeypatch.setattr(torch.cuda, "device_count", lambda: 0)
    monkeypatch.setattr(accelerator_mod, "TrainingAccelerator", CPUAccelerator)
    monkeypatch.setattr(tracker_mod, "TrainingTracker", ToyTracker)


def _config(tmp_path: Path, *, epochs: int = 3, patience: int = 0) -> TrainingConfig:
    return TrainingConfig(
        dataset=DatasetConfig(data_dir=tmp_path / "dataset"),
        lora=LoRAConfig(rank=4, alpha=8.0, dropout=0.0),
        optimizer=OptimizerConfig(optimizer_type="adamw", lr=0.01, weight_decay=0.0),
        epochs=epochs,
        early_stopping_patience=patience,
        early_stopping_min_delta=0.0,
        batch_size=1,
        grad_accum_steps=1,
        warmup_steps=0,
        precision="fp32",
        save_every_n_epochs=1,
        output_dir=tmp_path / "output",
        seed=7,
    )


def _patch_trainer_pipeline(monkeypatch: pytest.MonkeyPatch, trainer: LoRATrainer, batches: list[torch.Tensor]) -> None:
    monkeypatch.setattr(trainer, "_inject_lora", lambda model: model)

    def setup_dataloaders(_model: Any) -> None:
        trainer._train_loader = ToyDataLoader(batches)
        trainer._eval_loader = ToyDataLoader([batches[0]])

    monkeypatch.setattr(trainer, "_setup_dataloaders", setup_dataloaders)


def _train_step(
    batch: torch.Tensor,
    model: Any,
    optimizer: Any,
    accelerator: Any,
    global_step: int,
) -> tuple[float, dict[str, float]]:
    del optimizer, global_step
    loss = (model(batch) - 0.25).square().mean()
    accelerator.backward(loss)
    return float(loss.detach()), {}


def _assert_nested_equal(actual: Any, expected: Any) -> None:
    if isinstance(expected, torch.Tensor):
        assert isinstance(actual, torch.Tensor)
        torch.testing.assert_close(actual, expected)
    elif isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for key in expected:
            _assert_nested_equal(actual[key], expected[key])
    elif isinstance(expected, (list, tuple)):
        assert len(actual) == len(expected)
        for actual_item, expected_item in zip(actual, expected, strict=True):
            _assert_nested_equal(actual_item, expected_item)
    else:
        assert actual == expected


def _save_complete_checkpoint(manager: StateManager, model: ToyLoRAModel, epoch: int) -> Path:
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.01)
    scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=1, gamma=0.5)
    model(torch.ones(1, 2)).sum().backward()
    optimizer.step()
    scheduler.step()
    state = TrainingState(
        current_epoch=epoch,
        total_epochs=5,
        global_step=epoch * 2,
        best_eval_loss=0.5,
        best_epoch=1,
        early_stop_counter=1,
        train_loss_history=[0.9, 0.8],
        eval_loss_history=[0.7],
    )
    return manager.save(
        state,
        model_state_dict_fn=lambda: LoRATrainer._collect_lora_state_dict(model),
        optimizer_state_dict=optimizer.state_dict(),
        scheduler_state_dict=scheduler.state_dict(),
    )


def test_state_manager_complete_roundtrip(tmp_path: Path) -> None:
    model = ToyLoRAModel()
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.01)
    scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=1, gamma=0.5)
    model(torch.ones(1, 2)).sum().backward()
    optimizer.step()
    scheduler.step()

    state = TrainingState(
        current_epoch=2,
        total_epochs=4,
        global_step=6,
        best_eval_loss=0.25,
        best_epoch=1,
        early_stop_counter=2,
        train_loss_history=[0.9, 0.8, 0.7],
        eval_loss_history=[0.6, 0.5],
    )
    manager = StateManager(tmp_path / "checkpoints")
    checkpoint_dir = manager.save(
        state,
        model_state_dict_fn=lambda: LoRATrainer._collect_lora_state_dict(model),
        optimizer_state_dict=optimizer.state_dict(),
        scheduler_state_dict=scheduler.state_dict(),
    )

    assert manager.is_complete(checkpoint_dir)
    assert (checkpoint_dir / manager.OPTIMIZER_FILE).is_file()
    assert (checkpoint_dir / manager.SCHEDULER_FILE).is_file()
    assert list(checkpoint_dir.glob("*.tmp")) == []

    loaded = manager.load(checkpoint_dir, require_full=True)
    assert loaded.current_epoch == 2
    assert loaded.global_step == 6
    assert loaded.best_eval_loss == 0.25
    assert loaded.early_stop_counter == 2
    assert loaded.train_loss_history == [0.9, 0.8, 0.7]
    assert loaded.eval_loss_history == [0.6, 0.5]
    assert loaded.last_checkpoint_path == checkpoint_dir

    restored_model = ToyLoRAModel(seed=99)
    restored_optimizer = torch.optim.AdamW(restored_model.parameters(), lr=0.01)
    restored_scheduler = torch.optim.lr_scheduler.StepLR(restored_optimizer, step_size=1, gamma=0.5)
    weights = manager.load_weights(loaded)
    assert weights is not None
    restored_model.load_state_dict(weights, strict=False)
    manager.load_optimizer(loaded, restored_optimizer)
    manager.load_scheduler(loaded, restored_scheduler)

    _assert_nested_equal(restored_optimizer.state_dict(), optimizer.state_dict())
    _assert_nested_equal(restored_scheduler.state_dict(), scheduler.state_dict())
    _assert_nested_equal(
        {name: param for name, param in restored_model.named_parameters() if "lora" in name},
        {name: param for name, param in model.named_parameters() if "lora" in name},
    )


def test_load_latest_require_full_skips_incomplete_newer_checkpoint(tmp_path: Path) -> None:
    manager = StateManager(tmp_path / "checkpoints")
    complete_dir = _save_complete_checkpoint(manager, ToyLoRAModel(), epoch=1)

    # Legacy/default behavior still exposes the newest readable state.json.
    manager.save(TrainingState(current_epoch=2, global_step=4))
    incomplete_dir = manager.output_dir / "checkpoint-2"
    assert manager.load_latest() is not None
    assert manager.load_latest().current_epoch == 2  # type: ignore[union-attr]
    assert not manager.is_complete(incomplete_dir)

    fallback = manager.load_latest(require_full=True)
    assert fallback is not None
    assert fallback.current_epoch == 1
    assert fallback.last_checkpoint_path == complete_dir

    with pytest.raises(FileNotFoundError, match="optimizer.pt"):
        manager.load(incomplete_dir, require_full=True)


def test_legacy_checkpoint_reads_with_default_but_full_resume_rejects(tmp_path: Path) -> None:
    manager = StateManager(tmp_path / "checkpoints")
    legacy_dir = manager.output_dir / "checkpoint-7"
    legacy_dir.mkdir(parents=True)
    legacy_state = {
        "current_epoch": 3,
        "total_epochs": 5,
        "global_step": 9,
        "best_eval_loss": 0.4,
        "train_loss_history": [0.8],
        "eval_loss_history": [0.6],
    }
    (legacy_dir / manager.STATE_FILE).write_text(json.dumps(legacy_state), encoding="utf-8")

    loaded = manager.load(legacy_dir)
    assert loaded.current_epoch == 3
    assert loaded.global_step == 9
    assert loaded.early_stop_counter == 0
    assert manager.load_latest() is not None

    with pytest.raises(FileNotFoundError, match="optimizer.pt"):
        manager.load(legacy_dir, require_full=True)
    with pytest.raises(FileNotFoundError, match="optimizer.pt"):
        manager.load_optimizer(loaded, torch.optim.SGD(torch.nn.Linear(1, 1).parameters(), lr=0.1))
    with pytest.raises(FileNotFoundError, match="scheduler.pt"):
        manager.load_scheduler(loaded, torch.optim.lr_scheduler.StepLR(torch.optim.SGD([torch.ones(1)], lr=0.1), 1))


def test_trainer_resume_restores_epoch_boundary_state_and_skips_completed_epochs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    batches = [torch.tensor([[1.0, 2.0]]), torch.tensor([[2.0, 1.0]])]
    config = _config(tmp_path, epochs=3, patience=2)
    first_trainer = LoRATrainer(config)
    _patch_trainer_pipeline(monkeypatch, first_trainer, batches)

    first_calls: list[int] = []

    class SimulatedInterrupt(RuntimeError):
        pass

    def interrupting_step(batch: torch.Tensor, model: Any, optimizer: Any, accelerator: Any, global_step: int) -> Any:
        first_calls.append(global_step)
        if len(first_calls) == 5:
            raise SimulatedInterrupt("stop after two completed epochs")
        return _train_step(batch, model, optimizer, accelerator, global_step)

    eval_losses = iter([1.0, 2.0, 2.0])
    interrupted = first_trainer.train(
        ToyLoRAModel(seed=1),
        interrupting_step,
        eval_step_fn=lambda _batch, _model: (next(eval_losses), {}),
    )
    assert not interrupted.success
    assert "stop after two completed epochs" in interrupted.message
    assert first_calls == [0, 1, 2, 3, 4]

    checkpoint_dir = config.output_dir / "checkpoint-2"
    manager = StateManager(config.output_dir)
    checkpoint_state = manager.load(checkpoint_dir, require_full=True)
    assert checkpoint_state.current_epoch == 2
    assert checkpoint_state.global_step == 4
    assert checkpoint_state.early_stop_counter == 1
    assert checkpoint_state.best_eval_loss == 1.0
    assert len(checkpoint_state.train_loss_history) == 4
    assert checkpoint_state.eval_loss_history == [1.0, 2.0]

    expected_weights = manager.load_weights(checkpoint_state)
    expected_optimizer = torch.load(checkpoint_dir / manager.OPTIMIZER_FILE, map_location="cpu", weights_only=True)
    expected_scheduler = torch.load(checkpoint_dir / manager.SCHEDULER_FILE, map_location="cpu", weights_only=True)
    assert expected_weights is not None

    resumed_trainer = LoRATrainer(config)
    _patch_trainer_pipeline(monkeypatch, resumed_trainer, batches)
    resumed_calls: list[int] = []
    captured: dict[str, Any] = {}

    def resumed_step(batch: torch.Tensor, model: Any, optimizer: Any, accelerator: Any, global_step: int) -> Any:
        resumed_calls.append(global_step)
        if not captured:
            captured["weights"] = {
                name: param.detach().cpu().clone()
                for name, param in model.named_parameters()
                if "lora" in name.lower() and param.requires_grad
            }
            captured["optimizer"] = copy.deepcopy(optimizer.state_dict())
            captured["scheduler"] = copy.deepcopy(resumed_trainer._scheduler.state_dict())
        return _train_step(batch, model, optimizer, accelerator, global_step)

    resumed = resumed_trainer.train(
        ToyLoRAModel(seed=99),
        resumed_step,
        eval_step_fn=lambda _batch, _model: (next(eval_losses), {}),
        resume_from=str(checkpoint_dir),
    )

    assert resumed.success, resumed.message
    assert resumed.early_stopped
    assert resumed.total_epochs == 3
    assert resumed.total_steps == 6
    assert resumed.best_eval_loss == 1.0
    assert resumed_calls == [4, 5], "resume must not rerun either completed epoch"
    _assert_nested_equal(captured["weights"], expected_weights)
    _assert_nested_equal(captured["optimizer"], expected_optimizer)
    _assert_nested_equal(captured["scheduler"], expected_scheduler)
    assert len(resumed_trainer.train_loss_history) == 6
    assert resumed_trainer.eval_loss_history == [1.0, 2.0, 2.0]
    assert resumed_trainer.early_stop_counter == 2

    final_state = manager.load(config.output_dir / "checkpoint-3", require_full=True)
    assert final_state.current_epoch == 3
    assert final_state.global_step == 6
    assert final_state.early_stop_counter == 2


def test_trainer_resume_rejects_incomplete_checkpoint_without_training(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path, epochs=2)
    manager = StateManager(config.output_dir)
    legacy_dir = manager.output_dir / "checkpoint-1"
    legacy_dir.mkdir(parents=True)
    (legacy_dir / manager.STATE_FILE).write_text(json.dumps({"current_epoch": 1, "global_step": 2}), encoding="utf-8")

    trainer = LoRATrainer(config)
    _patch_trainer_pipeline(monkeypatch, trainer, [torch.ones(1, 2)])
    calls: list[int] = []

    def step(batch: torch.Tensor, model: Any, optimizer: Any, accelerator: Any, global_step: int) -> Any:
        calls.append(global_step)
        return _train_step(batch, model, optimizer, accelerator, global_step)

    result = trainer.train(ToyLoRAModel(), step, resume_from=str(legacy_dir))
    assert not result.success
    assert "不完整" in result.message
    assert calls == []


def test_collect_lora_state_rejects_empty_checkpoint() -> None:
    with pytest.raises(RuntimeError, match="LoRA"):
        LoRATrainer._collect_lora_state_dict(torch.nn.Linear(2, 2))
