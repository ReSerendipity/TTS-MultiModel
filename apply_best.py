"""把 regen_best.py 选中的 aligned.wav 应用为正式旁白（仅对 report.json 中记录的句子）。"""
import os
import sys
import json
import shutil

ROOT = os.environ.get('TTS_NARRATION_ROOT', r'D:\TRAE-Demo-Videos\2026-11-28')
proj = sys.argv[1]
folder = os.path.join(ROOT, proj, 'audio')
cand_root = os.path.join(folder, '_candidates')
report = json.load(open(os.path.join(cand_root, 'report.json'), encoding='utf-8'))

for rec in report:
    src = os.path.join(cand_root, f"{rec['idx']:02d}", 'aligned.wav')
    dst = os.path.join(folder, rec['file'])
    if not os.path.exists(src):
        print('MISSING', src)
        continue
    shutil.copy2(dst, dst + '.prebest') if not os.path.exists(dst + '.prebest') else None
    shutil.copy2(src, dst)
    print("APPLIED", rec['file'], "seed", rec['best']['seed'],
          "match", rec['best']['match'], "sim", rec['best']['sim'])
print('APPLY_DONE', proj, len(report))
