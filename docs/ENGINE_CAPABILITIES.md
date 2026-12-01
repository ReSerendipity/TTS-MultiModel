# 引擎接口与能力矩阵

> 核对基线：`3a8d959`（2026-11-28）。本文以源码注册表和实际路由为准，不以 README 宣传词或基类桩方法推断能力。

## 1. 统一接口

基础协议 `TTSEngine` 定义 7 个入口：`is_ready`、`load`、`unload`、`generate_voice_design`、`generate_voice_clone`、`generate_script`、`generate_streaming`（`app/integrated_app/engine_interface.py:41-210`）。可控扩展协议 `ControllableTTSEngine` 增加终极克隆、Prompt 续写和 LoRA 管理（`app/integrated_app/engine_interface.py:214`）。

注册表在 `_register_builtin_engines()` 中显式注册 7 个名字：6 套本地引擎加 1 个在线兜底引擎（`app/integrated_app/engine_interface.py:856-1012`）。`voicebox` 与 `step-audio-editx` 不实现 `TTSEngine`，分别走音频转换和音频编辑专用路由（`app/integrated_app/engine_interface.py:948-978`）。

## 2. 能力矩阵

| 注册名 | 定位 / 协议 | 真实可用能力 | 桩或不可用能力 | 输入 → 输出 | 采样率 | 语言 | 硬件 / 网络 | 主要路由 | 许可 |
|---|---|---|---|---|---|---|---|---|---|
| `voxcpm2` | 完整 `TTSEngine` + `ControllableTTSEngine` | 声音设计、克隆、终极克隆、剧本、流式、Prompt、LoRA | 无已知协议桩 | 文本/描述/参考音频 → 语音 | 48 kHz | 30 种，见 `config.yaml:38` | 本地权重；建议 GPU | `/api/generate/voxcpm_design`、`/voxcpm_clone`、`/voxcpm_ultimate`、`/voxcpm_prompt_continue`、`/voxcpm_script`、`/streaming_sse` | Apache-2.0 |
| `indextts2` | 结构覆盖 `TTSEngine`，真实能力较窄 | 零样本克隆、8 维情感向量、情感文本/音频、时长控制 | `generate_voice_design`、`generate_script`、`generate_streaming` 显式抛 `NotImplementedError`（`engines/indextts2_engine.py:1330-1442`） | 文本 + 参考音频 → 语音 | 22.05 kHz | zh/en/ja/es/ar | 本地权重；GPU | `/api/generate/indextts2` | bilibili Model Use License |
| `indextts20` | `IndexTTS2Engine` 薄子类 | 零样本克隆、情感控制 | 同 2.5；无显式时长控制 | 文本 + 参考音频 → 语音 | 22.05 kHz | zh/en | 本地权重；GPU | `/api/generate/indextts2`（按当前激活版本分流） | bilibili Model Use License |
| `breeze-tts2` | `BaseControllableTTSEngine` | 声音设计、克隆、终极克隆、流式、导演控制、副语言事件 | 剧本、Prompt、LoRA 为基类桩 | 文本/描述/参考音频 → 语音 | 24 kHz | zh/en | 本地权重；GPU；transformers 版本敏感 | `/api/generate/breeze_design`、`/breeze_clone`、`/breeze_direction` | BreezeBlue Research and Non-Commercial |
| `edge-tts` | 独立部分实现，非完整 `TTSEngine` | 文本转语音流式；主引擎不可用时兜底 | 声音设计、克隆、剧本、LoRA | 文本 → 在线语音 | 24 kHz | zh/en/ja/ko/es/fr/de/ar/ru/pt | 无本地权重；CPU；必须联网；可选 `edge-tts` 包 | `/api/generate/edge-tts/tts` | LGPL-3.0（库）；上游服务条款另行核实 |
| `voicebox` | 非 `TTSEngine` | 音频到音频音色转换 / 零样本音色迁移 | 文本合成、剧本、流式 | 源音频 + 目标参考音频 → 转换音频 | 22.05 kHz | zh/en/ja/ko/es/fr/de | 本地 OpenVoice 权重；CPU/GPU | `/api/generate/voicebox/convert` | MIT |
| `step-audio-editx` | 非 `TTSEngine` | 情绪/风格/副语言/语速音频编辑 | 文本合成、克隆、剧本 | 参考音频 + 转写 + 编辑指令 → 编辑音频 | 22.05 kHz | zh/en/ja/ko | 本地权重；GPU；上游代码包未随仓库分发 | `/api/generate/step-audio-editx/edit` | Apache-2.0 |

证据：注册元数据见 `app/integrated_app/engine_interface.py:877-1012`，配置见 `config.yaml:31-131`；VoxCPM2 路由见 `routes/generate/voxcpm2/design.py:83`、`clone.py:165`、`clone.py:301`、`clone.py:436`、`script.py:98`、`streaming.py:509`；IndexTTS 路由见 `routes/generate/indextts2/synthesize.py:180`；Breeze 路由见 `routes/generate/breeze_tts2/design.py:20`、`clone.py:21`、`direction.py:21`；Edge 路由见 `routes/generate/edge_tts.py:24-53`；Voicebox 与 Step 路由见 `routes/generate/voicebox/convert.py:106-117`、`routes/generate/step_audio_editx/edit.py:118-131`。

## 3. 目录职责树

```text
app/
  clean_launch.py                 # 推荐启动入口：选端口、完整性自检、打开浏览器
  integrated_app/
    app_server.py                 # FastAPI factory、中间件、路由发现、生命周期
    engine_interface.py           # TTSEngine / ControllableTTSEngine 协议与注册表
    model_registry.py             # 已加载引擎与当前激活引擎状态
    model_manager*.py             # 模型加载、切换、卸载
    generation.py                 # 长文本切分与生成流程
    text_segmenter.py             # 文本分段
    engines/                      # 各引擎适配器；voxcpm2/ 为包，其余为模块
    routes/generate/              # HTTP/HTMX 生成入口与专用引擎路由
    routes/                       # 音频、历史、训练、系统、模型下载等路由
    middleware/                   # 认证、CSRF、安全头、请求 ID 等
    security/                     # 内容安全、审计、完整性清单与验签
    training/                     # 配置、数据、加速器、trainer、checkpoint、追踪器
    templates/ static/ locales/   # Jinja/HTMX 前端、静态资源、5 语言词表
    observability/                # 指标、日志、SLO 与告警
    vendor/                       # 随仓库分发的上游代码副本
desktop/                          # Tauri v2 桌面壳
scripts/                          # 下载、门禁、构建、运维脚本
tests/                            # pytest、Playwright、前端 jsdom 冒烟
configs/ deploy/                  # 基线配置与 Kubernetes 清单
model/                            # 本地权重（不入库、禁止自动修改）
outputs/ personas/ data/ lora/    # 生成物、音色、运行数据、LoRA 产物
logs/ cache/                      # 日志与运行时缓存
docs/                             #  tracked 文档、ADR、模型卡与安全/运维规范
```

关键入口：`app/clean_launch.py:448`、`app/integrated_app/app_server.py:804`、`app/integrated_app/cli.py:1540`、`app/integrated_app/engine_interface.py:856`。

## 4. 构建、运行与测试

```bash
# 安装（按需选择训练 extras；不会下载模型权重）
python -m pip install -e ".[dev,training]"

# 运行 Web
python app/clean_launch.py
# 或显式 factory 启动
python -m uvicorn integrated_app.app_server:create_app --app-dir app --factory --host 127.0.0.1 --port 7869 --workers 1

# CLI
python app/integrated_app/cli.py --help

# 主测试（离线；e2e 默认不跑）
TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 \
  python scripts/run_python.py -m pytest tests/ -q --ignore=tests/e2e -p no:cacheprovider

# 静态检查
python scripts/run_python.py -m ruff check .
python scripts/run_python.py -m ruff format --check .

# 前端冒烟（仓库根没有 npm test）
cd tests && npm install && npm run test:frontend

# Python wheel
python -m build --wheel

# 桌面壳
cd desktop && npm run tauri dev
cd desktop && npm run build

# 容器
docker compose build
```

测试配置见 `pyproject.toml:318-322`；启动与测试约定见 `AGENTS.md:102-117`（本地维护、不随仓库分发）；桌面命令见 `desktop/README.md:38-60`；容器构建见 `Dockerfile:1-45`。
