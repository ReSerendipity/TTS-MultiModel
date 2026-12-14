"""把 regen_best.py 选中的 aligned.wav 应用为正式旁白（仅对 report.json 中记录的句子）。

需要环境变量 TTS_SAMPLE_DIR 指向旁白样本根目录（兼容旧名 TTS_NARRATION_ROOT）；未设置则报错退出。
"""

import json
import os
import shutil
import sys

ROOT = os.environ.get("TTS_SAMPLE_DIR") or os.environ.get("TTS_NARRATION_ROOT")
if not ROOT:
    sys.exit(
        "错误：未设置环境变量 TTS_SAMPLE_DIR（旁白样本根目录，兼容旧名 TTS_NARRATION_ROOT）；请先设置该变量再运行本脚本。"
    )
proj = sys.argv[1]
folder = os.path.join(ROOT, proj, "audio")
cand_root = os.path.join(folder, "_candidates")
with open(os.path.join(cand_root, "report.json"), encoding="utf-8") as f:
    report = json.load(f)

for rec in report:
    src = os.path.join(cand_root, f"{rec['idx']:02d}", "aligned.wav")
    dst = os.path.join(folder, rec["file"])
    if not os.path.exists(src):
        print("MISSING", src)
        continue
    shutil.copy2(dst, dst + ".prebest") if not os.path.exists(dst + ".prebest") else None
    shutil.copy2(src, dst)
    print("APPLIED", rec["file"], "seed", rec["best"]["seed"], "match", rec["best"]["match"], "sim", rec["best"]["sim"])
print("APPLY_DONE", proj, len(report))
