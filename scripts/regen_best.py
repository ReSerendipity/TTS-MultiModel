"""逐句多候选择优重生成旁白：ASR 匹配 + 说话人相似度 + 电音/破音检测，选最优并对齐原时长。
输入项目由命令行参数指定，结果写入 audio/_candidates/<idx>/，不直接覆盖原文件。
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
import json
import subprocess

import numpy as np
import soundfile as sf
from funasr import AutoModel

sys.path.insert(0, REPO)
from app.integrated_app.engines.voxcpm2.engine import VoxCPM2Engine  # noqa: E402
from app.integrated_app.model_registry import registry  # noqa: E402

from texts_data import TEXTS, norm  # noqa: E402

REF = os.path.join(ROOT, "_audio-samples", "sample-atlas-f-yujie-cool.wav")
ASR_MODEL = os.environ.get("TTS_ASR_MODEL", os.path.join(REPO, "model", "SenseVoiceSmall"))
SEEDS = [20261128, 20261129]  # 原 seed + 单句试跑验证有效的备选 seed，控制成本

proj = sys.argv[1]
ONLY = [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else None
texts = TEXTS[proj]
folder = os.path.join(ROOT, proj, "audio")
cand_root = os.path.join(folder, "_candidates")
os.makedirs(cand_root, exist_ok=True)

eng = VoxCPM2Engine()
eng.load()
tts = registry.voxcpm_model.tts_model
pc = tts.build_prompt_cache(prompt_text=None, prompt_wav_path=None, reference_wav_path=REF)
asr = AutoModel(model=ASR_MODEL, disable_update=True, device="cuda:0")


def feat(path):
    p = tts.build_prompt_cache(prompt_text=None, prompt_wav_path=None, reference_wav_path=path)
    x = p["ref_audio_feat"].float().cpu().numpy()
    return x.reshape(x.shape[0], -1).mean(axis=0)


def flatness(x):
    """谱平坦度：越高越像噪声/电音"""
    n = 2048
    seg = x[:n] if len(x) >= n else np.pad(x, (0, n - len(x)))
    s = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) + 1e-10
    return float(np.exp(np.log(s).mean()) / np.mean(s))


ref_feat = feat(REF)
report = []

for i, txt in enumerate(texts, 1):
    if ONLY and i not in ONLY:
        continue
    name = f"narration_{i:02d}.wav"
    if proj == "scan-memories" and i == 3:
        name = "narration_03b.wav"
    orig = os.path.join(folder, name)
    if not os.path.exists(orig):
        print(f"{i:02d} MISSING", flush=True)
        continue
    ox, sr = sf.read(orig)
    if ox.ndim > 1:
        ox = ox.mean(axis=1)
    orig_dur = len(ox) / sr
    ref_t = norm(txt)
    cdir = os.path.join(cand_root, f"{i:02d}")
    os.makedirs(cdir, exist_ok=True)
    results = []
    for seed in SEEDS:
        g = tts._generate_with_prompt_cache(
            target_text=txt, prompt_cache=pc, min_len=2, max_len=2000, inference_timesteps=10, cfg_value=2.0, seed=seed
        )
        w, _, _ = next(g)
        g.close()
        arr = w.squeeze(0).cpu().numpy().astype(np.float32)
        raw = os.path.join(cdir, f"raw_{seed}.wav")
        sf.write(raw, arr, 48000)
        norm_wav = os.path.join(cdir, f"cand_{seed}.wav")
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
                norm_wav,
            ],
            check=True,
        )
        os.remove(raw)
        x, _ = sf.read(norm_wav)
        r = asr.generate(input=norm_wav, language="zh")
        hyp = norm(r[0].get("text", ""))
        match = difflib.SequenceMatcher(None, ref_t, hyp).ratio()
        v = feat(norm_wav)
        sim = float(np.dot(ref_feat, v) / (np.linalg.norm(ref_feat) * np.linalg.norm(v) + 1e-12))
        fl = flatness(x)
        peak = float(np.abs(x).max())
        # 评分：ASR 匹配优先，相似度次之，电音/削波惩罚
        score = match * 0.55 + min(sim, 0.7) * 0.45 - max(0, fl - 0.35) * 0.5 - max(0, peak - 0.97) * 2
        results.append(
            dict(
                seed=seed,
                match=round(match, 4),
                sim=round(sim, 4),
                flat=round(fl, 4),
                peak=round(peak, 3),
                dur=round(len(x) / 48000, 3),
                score=round(score, 4),
                hyp=hyp[:40],
            )
        )
    best = max(results, key=lambda r: r["score"])
    # 对齐到原时长（atempo），避免字幕时间轴错位
    chosen = os.path.join(cdir, f"cand_{best['seed']}.wav")
    aligned = os.path.join(cdir, "aligned.wav")
    tempo = best["dur"] / orig_dur
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            chosen,
            "-af",
            f"atempo={tempo:.5f},loudnorm=I=-19:LRA=9:TP=-1.5",
            "-ar",
            "48000",
            "-ac",
            "1",
            aligned,
        ],
        check=True,
    )
    report.append(
        dict(idx=i, file=name, orig_dur=round(orig_dur, 3), tempo=round(tempo, 4), best=best, results=results)
    )
    print(
        f"{i:02d} best_seed={best['seed']} match={best['match']} sim={best['sim']} "
        f"flat={best['flat']} dur={best['dur']}->{orig_dur:.2f} tempo={tempo:.3f} score={best['score']}",
        flush=True,
    )

with open(os.path.join(cand_root, "report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print("DONE", proj, len(report), flush=True)
