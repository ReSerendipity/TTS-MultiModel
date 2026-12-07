# TTS-MultiModel 架构与运维边界（TTS-06）

本文只描述当前代码真实存在的数据流、引擎生命周期和失败模式；与 README 的营销表述冲突时，以本文和 `docs/ENGINE_CAPABILITIES.md` 为准。

## 1. 命名基线

| 对外展示 | 引擎 ID | 代码实现 | 关系 |
| --- | --- | --- | --- |
| VoxCPM2 | `voxcpm2` | `engines/voxcpm2_engine.py` | 默认 TTS 引擎 |
| IndexTTS 2.5 / 2.0 | `indextts2` / `indextts20` | `engines/indextts2_engine.py` | 同一适配层两个权重档 |
| **Voicebox VC** | `voicebox` | `engines/voicebox_engine.py` | 音频→音频音色转换；底层用 **OpenVoice ToneColorConverter** |
| Step-Audio-EditX | `step-audio-editx` | `engines/step_audio_editx_engine.py` | 音频编辑，不实现 `TTSEngine` |
| Breeze TTS 2 | `breeze-tts2` | `engines/breeze_tts2_engine.py` | 独立 venv，transformers 4.57.3 |
| Edge-TTS | `edge-tts` | `engines/edge_tts_engine.py` | 在线兜底，CPU 可用 |

**不要**把 `Voicebox` 写成 `Breeze`，也不要把 `OpenVoice` 当作引擎 ID：`OpenVoice` 只是 Voicebox VC 的上游模型实现。README 里的引擎列表统一写作 “Voicebox VC（OpenVoice）”。

## 2. 进程与模块

```
Web UI / CLI / OpenAI 兼容 API
        │
        ▼
app/integrated_app/app_server.py  (FastAPI)
        ├── routes/generate/*        合成、克隆、转换、编辑路由
        ├── engine_interface.py      7 个引擎的注册表与能力声明
        ├── model_manager*.py        加载 / 切换 / 卸载 / 显存预检
        ├── engines/*                各引擎适配层
        ├── history_db.py            SQLite 历史与任务
        └── outputs/ + personas/     音频产物与音色库
```

- **单进程常驻服务**：默认 `python app/clean_launch.py`，端口 7869；CLI 通过 `--server` / `TTS_CLI_SERVER` / `app/.server_port` 发现常驻服务。
- **路由层不做推理**：参数校验后调用引擎实例；长任务通过任务队列/后台线程执行，HTTP 只返回任务或结果引用。
- **历史库**：SQLite 保存任务状态、参数、产物路径；音频文件落 `outputs/`，不把大二进制写进 DB。

## 3. 引擎生命周期

1. **未加载**：注册表有元数据，实例为 `None`；`/api/engines/list` 仍可返回能力与 `ready=false`。
2. **加载**：`load_*` 前先做显存预检；若已有驻留引擎，先 `unload_model()` 清场，再加载目标引擎，避免 12GB 卡上双引擎叠加。
3. **就绪**：实例可用，路由可调用；同一时刻默认只保留一个重型 TTS 引擎（Voicebox/Step 为专用转换/编辑路径）。
4. **切换**：`switch_engine()` 先卸载再加载；失败时保留错误状态，不把半加载实例标成 ready。
5. **卸载**：`unload_model()` / `unload_all_models()` 释放引用并清 CUDA 缓存；退出时由 lifespan 统一收尾。

## 4. 典型请求数据流

**合成（VoxCPM2 / IndexTTS / Breeze）**

`POST /api/generate/...` → 路由校验文本/参考音频/参数 → `model_manager` 确保目标引擎就绪 → 引擎 `generate*()` → 写 `outputs/<date>/...wav` → `history_db` 落任务与产物 → 返回 `audio_path` / `task_id`。

**Voicebox 转换**

`POST /api/generate/voicebox/convert` → 校验源音频与目标音色参考 → `VoiceboxEngine.convert()` 调 OpenVoice `ToneColorConverter` → 输出转换音频 → 落历史。

**CLI**

`tts-multimodel ...` → 发现常驻服务则走 HTTP；否则进程内直调服务层。服务未加载模型时自动调用一次 `/api/model/load` 并重试；仍失败返回 `NOT_READY`（退出码 3）。

## 5. 失败模式与诊断

| 现象 | 根因 | 诊断 / 处理 |
| --- | --- | --- |
| `NOT_READY`，提示缺依赖 | 引擎依赖未安装或权重缺失 | 看返回的 `detail`；跑 `tts-multimodel engines info <id>`；不要伪造 ready |
| Breeze 输出噪音 | 主进程 transformers 5.x 与 Breeze 要求的 4.57.3 不兼容 | 使用隔离 venv（`TTS_BREEZE_VENV` 或 CLI 自动委托），确认实际解释器 |
| 加载 503 `INSUFFICIENT_VRAM` | 显存预检不足或旧引擎未卸载 | 看 `model_manager_core/load.py` 日志中的卸载/预检行；先卸载再加载 |
| Voicebox 报模型目录不存在 | `models.engines.voicebox.model_dir` 未指向 OpenVoice 权重 | 检查 `config.yaml` 与 `model/OpenVoice/`；Voicebox 不等于 Breeze |
| Edge-TTS 失败 | 无网络或系统语音包缺失 | 切本地引擎；Edge 只作兜底 |
| 历史有记录但音频 404 | `outputs/` 被清理或路径漂移 | 以 DB 的 `output_path` 为准检查文件；不要只看 UI 缓存 |

## 6. 维护者最小验证

```powershell
# 引擎能力与就绪状态（不触发推理）
.\.venv\Scripts\python.exe -m app.integrated_app.cli engines list --json

# 文档漂移门禁
.\.venv\Scripts\python.exe scripts\docs_drift_check.py

# 引擎契约测试（无权重路径）
.\.venv\Scripts\python.exe -m pytest tests\test_engine_capability_contract.py -q
```

真实权重推理属于 GPU 夜跑范围，不在本文的常规验证内；没有实测数据时不得在 UI/README 标注 `MODEL_TESTED`。
