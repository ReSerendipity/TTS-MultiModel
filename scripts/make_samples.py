"""生成试听样本：问题句的原版 + 换 seed 版，供用户对比。

需要环境变量 TTS_SAMPLE_DIR（兼容旧名 TTS_NARRATION_ROOT）指向旁白样本根目录；未设置则报错退出。
"""

import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ROOT = os.environ.get("TTS_SAMPLE_DIR") or os.environ.get("TTS_NARRATION_ROOT")
if not ROOT:
    sys.exit(
        "错误：未设置环境变量 TTS_SAMPLE_DIR（旁白样本根目录，兼容旧名 TTS_NARRATION_ROOT）；请先设置该变量再运行本脚本。"
    )

import subprocess

import soundfile as sf

sys.path.insert(0, REPO)
from app.integrated_app.engines.voxcpm2.engine import VoxCPM2Engine  # noqa: E402
from app.integrated_app.model_registry import registry  # noqa: E402

from texts_data import TEXTS  # noqa: E402

REF = os.path.join(ROOT, "_audio-samples", "sample-atlas-f-yujie-cool.wav")
OUT = os.path.join(ROOT, "_review", "verify_2026-12-03", "samples")

# (项目, 句号, 说明)
JOBS = [
    ("bookspine-wall", 4, "长静音问题句"),
    ("bookspine-wall", 9, "之前用了不同 seed"),
    ("bookspine-wall", 2, "ASR 匹配率 0.762"),
    ("object-atlas", 6, "ASR 匹配率 0.667"),
    ("scan-memories", 3, "补丁句，文本不同"),
    ("subject-courseware-studio", 4, "ASR 匹配率 0.878"),
]
SEEDS = [20261128, 20261129, 20261130]

os.makedirs(OUT, exist_ok=True)
eng = VoxCPM2Engine()
eng.load()
tts = registry.voxcpm_model.tts_model
pc = tts.build_prompt_cache(prompt_text=None, prompt_wav_path=None, reference_wav_path=REF)

for proj, idx, note in JOBS:
    txt = TEXTS[proj][idx - 1]
    folder = os.path.join(ROOT, proj, "audio")
    name = f"narration_{idx:02d}.wav"
    if proj == "scan-memories" and idx == 3:
        name = "narration_03b.wav"
    # 原版（实际入片文件）
    orig = os.path.join(folder, name)
    stem = f"{proj}_s{idx:02d}"
    if os.path.exists(orig):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", orig, os.path.join(OUT, f"{stem}_ORIG.wav")], check=True)
    # 各 seed 新生成
    for seed in SEEDS:
        g = tts._generate_with_prompt_cache(
            target_text=txt, prompt_cache=pc, min_len=2, max_len=2000, inference_timesteps=10, cfg_value=2.0, seed=seed
        )
        w, _, _ = next(g)
        g.close()
        arr = w.squeeze(0).cpu().numpy().astype("float32")
        raw = os.path.join(OUT, f"_raw_{stem}_{seed}.wav")
        sf.write(raw, arr, 48000)
        dest = os.path.join(OUT, f"{stem}_seed{seed}.wav")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                raw,
                "-af",
                "loudnorm=I=-19:LRA=9:TP=-1.5",
                "-ar",
                "48000",
                "-ac",
                "1",
                dest,
            ],
            check=True,
        )
        os.remove(raw)
    print("SAMPLES", stem, note, flush=True)

print("ALL_SAMPLES_DONE", OUT, flush=True)
