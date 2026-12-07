# TTS-07 流式/长文本/并发电量基准

- 状态：`MEASURED`
- 实测：`True`
- 原因：http://127.0.0.1:8000

| 场景 | 请求数 | 成功 | TTFB p50 | TTFB p95 | 总耗时 p50 | 总耗时 p95 |
|---|---:|---:|---:|---:|---:|---:|
| stream-short | 1 | 1 | 1.2103 | 1.2103 | 5.3234 | 5.3234 |
| long-text | 1 | 1 | 0.6353 | 0.6353 | 244.6468 | 244.6468 |
| concurrency | 4 | 4 | 4.3374 | 5.9604 | 5.7359 | 7.4234 |

## 运行方法

```powershell
python scripts/bench_tts07.py --base-url http://127.0.0.1:8000 --concurrency 2
```

真实测量需本地服务已加载引擎；无 GPU/未加载权重时脚本保持 `BLOCKED-GPU`，
不伪造 TTFB 或 p50/p95。
