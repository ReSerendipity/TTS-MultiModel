"""针对书脊第 2 句（10-12s 读音奇怪）做 12 个 seed 细筛，输出 ASR 转录与样本。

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

import difflib
import subprocess

import numpy as np
import soundfile as sf
from funasr import AutoModel

sys.path.insert(0, REPO)
from app.integrated_app.engines.voxcpm2.engine import VoxCPM2Engine  # noqa: E402
from app.integrated_app.model_registry import registry  # noqa: E402

from texts_data import norm  # noqa: E402

REF = os.path.join(ROOT, "_audio-samples", "sample-atlas-f-yujie-cool.wav")
OUT = os.path.join(ROOT, "_review", "verify_2026-12-03", "samples", "s02_fine")
TEXT = "从《诗经》到当代，一部不落。"
SEEDS = list(range(20261128, 20261140))

os.makedirs(OUT, exist_ok=True)
eng = VoxCPM2Engine()
eng.load()
tts = registry.voxcpm_model.tts_model
pc = tts.build_prompt_cache(prompt_text=None, prompt_wav_path=None, reference_wav_path=REF)
ASR_MODEL = os.environ.get("TTS_ASR_MODEL", os.path.join(REPO, "model", "SenseVoiceSmall"))
asr = AutoModel(model=ASR_MODEL, disable_update=True, device="cuda:0")

ref_t = norm(TEXT)
results = []
for seed in SEEDS:
    g = tts._generate_with_prompt_cache(
        target_text=TEXT, prompt_cache=pc, min_len=2, max_len=2000, inference_timesteps=10, cfg_value=2.0, seed=seed
    )
    w, _, _ = next(g)
    g.close()
    arr = w.squeeze(0).cpu().numpy().astype("float32")
    raw = os.path.join(OUT, f"_raw_{seed}.wav")
    sf.write(raw, arr, 48000)
    dest = os.path.join(OUT, f"seed{seed}.wav")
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
    r = asr.generate(input=dest, language="zh")
    hyp = norm(r[0].get("text", ""))
    match = difflib.SequenceMatcher(None, ref_t, hyp).ratio()
    x, _ = sf.read(dest)
    # 静音检测
    silent = np.abs(x) < 1e-4
    runs, cur = [], 0
    for v in silent:
        if v:
            cur += 1
        elif cur:
            runs.append(cur)
            cur = 0
    if cur:
        runs.append(cur)
    maxsil = max(runs, default=0) / 48000
    results.append((match, seed, round(len(x) / 48000, 2), round(maxsil, 2), hyp))
    print(f"seed={seed} match={match:.3f} dur={len(x) / 48000:.2f} maxsil={maxsil:.2f} HYP={hyp}", flush=True)

print("\nTOP5")
for r in sorted(results, reverse=True)[:5]:
    print(r)
# 原版对比
orig = os.path.join(ROOT, "bookspine-wall", "audio", "narration_02.wav")
r = asr.generate(input=orig, language="zh")
print("ORIG HYP", norm(r[0].get("text", "")), flush=True)
