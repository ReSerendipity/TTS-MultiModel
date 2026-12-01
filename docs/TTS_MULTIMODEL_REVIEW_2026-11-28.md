# TTS-MultiModel 四块审查与 checkpoint 恢复报告

- 审查基线：`3a8d95981b2849eeda9fdb41c7c9e5a200460f84`（2026-11-27）
- 仓库规模：884 次提交、1700 个 tracked 文件；审查开始时工作区干净
- 审查方式：源码/配置/测试静态核查 + 离线 CPU 回归；未下载模型权重，未生成或伪造 UI 截图
- 本轮改动：checkpoint MVP、引擎能力文档、README 文档漂移修正；未 commit、未 push、未升级依赖、未修改用户数据

## 一、代码审查

### 1.1 问题清单

| ID | 严重度 | 状态 | 位置与证据 | 原因 / 后果 | 最小修法 |
|---|---|---|---|---|---|
| C-01 | **P0** | 未修 | `app/integrated_app/routes/generate/utils.py:1847-1895`；`tests/test_generation_pipeline.py:95-112` | `asyncio.wait_for` 只取消 Future，不会终止 `run_in_executor` 中的 GPU 线程；`finally` 却立即释放信号量。超时后新请求会与仍在运行的推理并发，可能 OOM 或串扰。现有测试只断言信号量释放，未断言工作线程已退出。 | 信号量由 GPU 工作线程在真正结束时释放；超时仅设置取消令牌并返回超时态，或改为单线程 GPU 执行器。 |
| C-02 | **P0** | 未修 | `app/integrated_app/routes/generate/utils.py:69,469-486`；`app/integrated_app/model_manager_core/unload.py:11-23`；`app/integrated_app/routes/model.py:293-311`；`tests/test_generation_pipeline.py:158-175` | 生成许可按引擎隔离，并非进程级 GPU 全局锁；不同引擎可同时推理，卸载/切换也可与推理竞态。`unload_model()` 虽获取模型锁，但生成路径不持有同一租约。 | 所有推理、加载、切换、卸载共用进程级 GPU 租约或单线程执行器，并持有到同步调用结束。 |
| C-03 | **P1** | 未修 | `app/integrated_app/routes/generate/voxcpm2/streaming.py:1172-1196`；`app/integrated_app/engines/voxcpm2/streaming.py:413-427`；`app/integrated_app/routes/generate/utils.py:2055-2074` | 取消接口无 `task_id`，直接取消全局进度单例；流式成功路径也调用 `cancel()`；取消异常最终仍计为失败。会造成 UI/SSE 终态串任务、成功率污染、无法取消指定排队任务。 | 建立 `task_id -> CancellationToken` 注册表；终态只迁移一次；取消不计失败。 |
| C-04 | **P1** | 未修 | `app/integrated_app/routes/sse.py:186-245,265-278` | 工作线程直接操作 `asyncio.Queue` / `Event`，无运行循环时 `_get_loop()` 返回 `None`，退化为线程内 `sleep`。可能丢失唤醒、延迟状态并产生调试噪声。 | 订阅时绑定事件循环；队列与 Event 操作统一走 `call_soon_threadsafe`，删除线程内 `sleep`。 |
| C-05 | **P1** | **已修（现代 Trainer）** | 基线 `3a8d959`：`app/integrated_app/training/trainer.py:487-489,552-560` 与 `app/integrated_app/training/state.py:261-266`；修复后见 `app/integrated_app/training/trainer.py:405-440,523-581`、`app/integrated_app/training/state.py:263-359,441-594` | 基线 `resume_from` 只有 TODO；保存调用使用 `model/optimizer/scheduler/epoch/...`，但 `StateManager.save()` 只接受 `state/suffix/model_state_dict_fn`，默认首次 epoch 保存即 `TypeError`。 | 已按 epoch 边界保存/恢复 LoRA 权重、optimizer、scheduler、计数与历史；不完整 checkpoint 明确失败或回退。 |
| C-06 | **P1** | 未修 | `app/integrated_app/generation.py:215-218,247-251`；`tests/test_generation.py:12-29` | 未闭合 `[` 使 `bracket_depth > 0`，达到 `max_chars` 后仍持续累积，最终返回超长单段。离线复现：输入 10200 字符、`max_chars=200`，输出 `1` 段、长度 `10200`。可导致模型超限或 OOM。 | 未闭合括号按普通字符处理，并增加强制硬切；补未闭合括号回归。 |
| C-07 | **P1** | 未修 | `app/integrated_app/routes/generate/utils.py:1366-1369` | 上传文件先 `await upload_file.read()` 全量读入内存，再检查 `MAX_UPLOAD_SIZE_BYTES`；超大请求会先造成内存耗尽，大小限制失去防护意义。 | 分块读取并实时计数，超限立即中止、清理临时文件。 |
| C-08 | **P1**（公网暴露时风险升级） | **已修（upload_id）** | `app/integrated_app/routes/generate/utils.py:1347-1371`；`app/integrated_app/routes/generate/voxcpm2/clone.py:249,389`；`app/integrated_app/routes/generate/voxcpm2/streaming.py:192`；`tests/test_audio_upload_policy.py:316-395` | 基线 `ref_audio_path` 可未经目录约束直接进入引擎。现已只接受 `/api/upload/audio` 返回的合法 `upload_id`，由服务端在 `outputs/uploads/` 内唯一映射；任意本地路径直接拒绝。 | 已完成；UploadFile 与 Persona 优先级保持不变。 |
| C-09 | **P1**（供应链门禁缺失） | **已修 fail-closed；revision 固定未做** | `scripts/download_models.py:259-326`；`scripts/verify_model_checksums.py:49-95`；`tests/test_model_checksum_policy.py:73-168` | 基线两处读取 `docs/SHA256SUMS.models`，但该文件不存在；下载校验退化为“存在权重且大于 1MB”，损坏或替换文件可通过。现已改为清单缺失、空清单、无有效条目或当前模型无哈希条目均失败；`--no-verify` 只跳过哈希，不跳过 required。官方仓库 revision 仍未固定。 | fail-closed 已完成；revision 固定需权威 revision 清单，真实下载链路**未验证**。 |
| C-10 | **P2** | **已修（30s / 413）** | `app/integrated_app/config_models.py:677-682`；`config.yaml:220`；`app/integrated_app/routes/generate/utils.py:1296-1447`；`app/integrated_app/routes/audio.py:461-536`；`tests/test_audio_upload_policy.py:188-275` | 基线独立上传跳过最小时长/静音校验，通用上传无最大时长。现已共用 min/max 校验，默认 3~30 秒；超长返回 413 并清理文件，两个上传入口解码失败也 fail-closed。 | 已完成；辅助函数默认兼容行为仍保留 fail-open，上传入口显式 fail-closed。 |
| C-11 | **P2** | 未修 | `app/integrated_app/model_download_manager.py:58-66`；`tests/test_model_download_api.py:261-272` | 目录内任意一个非 `.lock` 文件即判定 `installed=True`；中断下载留下的 README 或分片也会显示“已安装”。 | 校验全部 `required` 文件，或只认成功校验后写入的安装标记。 |
| C-12 | **P2** | 未修 | `app/integrated_app/engine_interface.py:478-510,1040-1070`；`app/integrated_app/routes/generate/engine_discovery.py:54-66`；`app/integrated_app/engines/indextts2_engine.py:1330-1442` | `BaseTTSEngine` 自带全部 Controllable 桩方法，任意子类都会被探测为“可控”；IndexTTS 的 design/script/streaming 虽显式抛 `NotImplementedError`，仍会被 `hasattr` 报为存在。 | 将增强桩移到独立基类，并以显式能力元数据/契约测试替代纯 `hasattr`。 |
| C-13 | **P2** | 未修 | `config.yaml:55,70` 与 `app/integrated_app/engine_interface.py:930,944` | IndexTTS 2.5/2.0 在配置中 `requires_gpu=true`，注册表中却为 `false`，两处事实源冲突，可能影响 UI 预检与能力展示。 | 统一以配置或注册表为单一事实源，并加双向一致性测试。 |

## 二、功能开发：checkpoint 断点恢复

### 2.1 三种方案与取舍

| 方案 | 能力 | 影响面 | 取舍 |
|---|---|---|---|
| **A. epoch 边界完整恢复（本轮采用）** | 保存/恢复 LoRA 权重、optimizer、scheduler、epoch/step、loss 历史、best loss、早停计数 | `training/state.py`、`training/trainer.py`、新增测试 | 最小可用且状态完整；不支持 epoch 内恢复，不保证 bitwise 复现 |
| B. 复用现有训练脚本 schema | 统一 `step_* / latest / optimizer.pth / scheduler.pth / training_state.json` | Trainer、脚本、测试 | 兼容现有脚本 checkpoint，但重构面较大 |
| C. 任意 step 精确恢复 | 增加数据游标、RNG、AMP scaler、DDP 状态、版本化 manifest | state/trainer/data/accelerator | 能力最完整，复杂度、磁盘与回归风险最高 |

### 2.2 改动前影响面

- 代码：`app/integrated_app/training/state.py`、`app/integrated_app/training/trainer.py`
- 测试：新增 `tests/training/test_trainer_checkpoint.py`
- 文档：新增 `docs/ENGINE_CAPABILITIES.md`，更新 `README.md`、`docs/README.md`、`docs/INDEX.md`
- 非目标：不修 C-01～C-04 并发问题、不修安全审计项、不升级依赖、不切换 Web 实际训练入口、不下载权重、不修改用户数据

### 2.3 实现要点

- `TrainingState.current_epoch` 统一为“已完成 epoch 数”；新增 `early_stop_counter` 持久化字段，并把 `PERSISTENT_FIELDS` 修正为类级 `ClassVar`（`app/integrated_app/training/state.py:81,102-126`）。
- `StateManager.save()` 新增 optimizer/scheduler 状态参数，使用临时文件 + `os.replace` 原子写入（`app/integrated_app/training/state.py:263-375`）。
- 新增指定目录加载、完整性检查、最新完整 checkpoint 回退、optimizer/scheduler 恢复；缺文件时 fail-fast（`app/integrated_app/training/state.py:441-594`）。
- Trainer 在 accelerator prepare 后恢复 LoRA 权重、optimizer、scheduler、global step、loss 历史、best loss 与早停计数，并从已完成 epoch 继续（`app/integrated_app/training/trainer.py:523-583`）。
- epoch 完成即更新 `current_epoch=epoch+1`，早停触发也先落盘（`app/integrated_app/training/trainer.py:616-645`）。
- 回归覆盖：完整 roundtrip、不完整新 checkpoint 回退、旧 checkpoint 兼容读取但拒绝完整恢复、中断后跳过已完成 epoch、optimizer/scheduler 状态恢复、空 LoRA 权重拒绝（`tests/training/test_trainer_checkpoint.py:174-391`）。

### 2.4 自测命令与结果

```bash
TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 \
  python scripts/run_python.py -m pytest \
  tests/training tests/test_training_routes.py tests/test_lora_training_config.py \
  -q -p no:cacheprovider
```

结果：**156 passed, 2 warnings in 11.33s**。警告为 `pynvml` 与 `torch.jit.script` 弃用提示，不影响断言。

```bash
python scripts/run_python.py -m ruff check \
  app/integrated_app/training/state.py \
  app/integrated_app/training/trainer.py \
  tests/training/test_trainer_checkpoint.py
python scripts/run_python.py -m ruff format --check \
  app/integrated_app/training/state.py \
  app/integrated_app/training/trainer.py \
  tests/training/test_trainer_checkpoint.py
python scripts/run_python.py -m py_compile \
  app/integrated_app/training/state.py \
  app/integrated_app/training/trainer.py \
  tests/training/test_trainer_checkpoint.py
git diff --check
```

结果：ruff lint、格式检查、py_compile、`git diff --check` 全部通过。

### 2.5 边界与未覆盖

- 当前 Web 训练仍启动 `scripts/train_voxcpm_finetune.py`（`app/integrated_app/routes/training.py:503-515`）；现代 `training/` 模块明确标注“实际训练路径未接线”（`app/integrated_app/training/__init__.py:3-9`）。因此本轮 MVP 对直接调用 `LoRATrainer` 的调用方生效，尚未切换到 Web 训练链。
- 仅使用 CPU toy model/DataLoader，未运行真实模型或 GPU 训练。
- 未实现 RNG、AMP scaler、DDP 的精确恢复；多文件 checkpoint 依赖完整性检测与回退，不提供跨文件事务。

## 三、安全审计

### 3.1 风险点

| ID | 严重度 | 位置与证据 | 风险 | 加固建议 |
|---|---|---|---|---|
| S-01 | **P1** | `app/integrated_app/routes/generate/voicebox/convert.py:156-159`；`app/integrated_app/routes/generate/step_audio_editx/edit.py:165-168`；`app/integrated_app/engines/voicebox_engine.py:328,348-355`；`app/integrated_app/engines/step_audio_editx_engine.py:433,459` | `output_format` 未做枚举/分隔符校验就参与路径拼接，引擎会创建父目录并写盘。纯路径演算显示 `outputs/voicebox_convert_1.x/../../escaped.wav` 可解析到 `outputs` 外，存在越权写文件风险。 | 严格枚举为 `wav`；拒绝 `/`、`\\`、`..`；统一用 `Path.resolve().relative_to(outputs.resolve())` 校验。 |
| S-02 | **P1** | `app/integrated_app/routes/system/settings.py:59-73,338-349,596-643` | 运行时设置采用任意 JSON 深合并；黑名单只覆盖精确叶子路径，未覆盖 `security`、`rate_limit` 等安全段，也未拒绝 `null`/未知段。可关闭内容安全、审计、PII 加密、完整性强制等。 | 改用 Pydantic 可变字段白名单；拒绝 `null`/未知段；`security/rate_limit/api_auth/runtime` 禁止热更新。 |
| S-03 | **P1**（暴露面相关） | `app/integrated_app/config_models.py:507`；`app/integrated_app/app_server.py:1135-1148`；`app/integrated_app/routes/model_downloads.py:46-49`；`app/integrated_app/routes/system/health.py:590-610` | API Auth 默认关闭；防非回环绑定只存在于 `run_server()`。直接以 factory 启动时，模型下载、强制关机、日志兼容接口缺少端点级回环/认证依赖。 | 敏感端点统一增加 loopback 或认证依赖；factory 启动文档明确要求反向代理认证。 |
| S-04 | **P1** | 同 C-07：`app/integrated_app/routes/generate/utils.py:1366-1369` | 上传全量读内存，大小检查滞后，存在内存 DoS。 | 分块读取、超限即停。 |
| S-05 | **P1**（暴露面相关） | `app/integrated_app/routes/generate/utils.py:1347-1371`；`app/integrated_app/routes/generate/voxcpm2/clone.py:249,389`；`app/integrated_app/routes/generate/voxcpm2/streaming.py:192` | 基线任意参考路径可绕过上传校验并读取服务器本地音频；现已改为 upload_id 白名单映射，任意路径拒绝。 | 已完成；符号链接越界与多匹配均拒绝。 |
| S-06 | **P1** | `scripts/download_models.py:259-326`；`scripts/verify_model_checksums.py:49-95` | 基线权重哈希清单缺失时 fail-open；现已改为 fail-closed，缺清单/空清单/无模型条目均失败。 | 已完成代码加固；真实下载链路**未验证**。 |
| S-07 | **P2** | `app/integrated_app/config_models.py:677-682`；`app/integrated_app/routes/generate/utils.py:1296-1447`；`app/integrated_app/routes/audio.py:461-536` | 基线最小时长/静音校验不统一且无最大时长；现已共用 3~30 秒校验，超长 413 并清理，上传入口解码失败也拒绝。 | 已完成；真实 UI 上传**未验证**。 |
| S-08 | **P2** | `app/integrated_app/middleware/security_headers.py:31-42` | CSP 允许 `unsafe-inline` 与 `unsafe-eval`，XSS 防护主要依赖转义；后续引入动态 HTML 时风险会放大。 | 外链脚本、事件委托、nonce/hash CSP，移除 `unsafe-eval`。 |

### 3.2 已核查的正向控制

- Jinja2 使用默认 HTML 自动转义（`app/integrated_app/app_server.py:963`）；模板中唯一 `|safe` 是服务端生成的进度条片段（`app/integrated_app/templates/partials/progress_bar.html:2`），其 phase 当前均为代码常量（`app/integrated_app/progress.py:262-338`），未发现用户可控注入链。
- 音频下载有白名单与 realpath 目录约束（`app/integrated_app/routes/audio.py:137-179`）。
- 上传路径具备扩展名、大小、魔数校验（`app/integrated_app/routes/audio.py:454-510`；`app/integrated_app/routes/generate/utils.py:1361-1387`）。
- 状态变更请求有 CSRF 中间件（`app/integrated_app/middleware/csrf.py:127-138`）。
- 未发现用户可控 URL 的直接 SSRF；模型下载 key 走白名单（`app/integrated_app/routes/model_downloads.py:46-54`）。

### 3.3 依赖升级影响面

本轮**未升级任何依赖**。后续若为安全告警升级 `accelerate`，需注意它被 vendored IndexTTS 精确钉在 `1.8.1`，升版会破坏 IndexTTS 引擎依赖图，必须做真实推理冒烟（`pyproject.toml:141-150`；`docs/SECURITY_DEPENDABOT_TRIAGE.md:54`）。CSP 收紧主要是前端改造，不必然需要升级依赖，但影响所有内联脚本与 Alpine 表达式。

## 四、结构梳理与文档

### 4.1 真实引擎能力矩阵

注册表真实登记 **7 个名字：6 套本地引擎 + Edge-TTS 在线兜底**（`app/integrated_app/engine_interface.py:856-1012`）。完整矩阵见 `docs/ENGINE_CAPABILITIES.md:11-23`。

| 引擎 | 协议定位 | 真实能力 | 主要入口 |
|---|---|---|---|
| `voxcpm2` | 完整 `TTSEngine` + `ControllableTTSEngine` | 设计、克隆、终极克隆、剧本、流式、Prompt、LoRA | `/api/generate/voxcpm_design` 等 |
| `indextts2` | 结构覆盖 `TTSEngine`，真实仅克隆/情感/时长 | 零样本克隆、8 维情感、情感文本/音频、时长控制 | `/api/generate/indextts2` |
| `indextts20` | `IndexTTS2Engine` 薄子类 | 克隆、情感控制；无显式时长控制 | `/api/generate/indextts2` |
| `breeze-tts2` | `BaseControllableTTSEngine` | 设计、克隆、终极克隆、流式、导演控制、副语言事件 | `/api/generate/breeze_design` 等 |
| `edge-tts` | 独立部分实现 | 文本转语音流式、主引擎不可用兜底 | `/api/generate/edge-tts/tts` |
| `voicebox` | 非 `TTSEngine` | 音频到音频音色转换 | `/api/generate/voicebox/convert` |
| `step-audio-editx` | 非 `TTSEngine` | 情绪/风格/副语言/语速音频编辑 | `/api/generate/step-audio-editx/edit` |

### 4.2 目录职责树

```text
app/
  clean_launch.py                 # 推荐启动入口
  integrated_app/
    app_server.py                 # FastAPI factory、中间件、路由发现、生命周期
    engine_interface.py           # TTSEngine / ControllableTTSEngine 与注册表
    model_registry.py             # 已加载引擎与当前激活引擎状态
    model_manager*.py             # 模型加载、切换、卸载
    generation.py                 # 长文本切分与生成流程
    engines/                      # 各引擎适配器
    routes/generate/              # HTTP/HTMX 生成与专用引擎路由
    middleware/ security/         # 认证、CSRF、安全头、内容安全、审计、完整性
    training/                     # 配置、数据、加速器、trainer、checkpoint、追踪器
    templates/ static/ locales/   # Jinja/HTMX 前端、静态资源、5 语言词表
    observability/                # 指标、日志、SLO、告警
    vendor/                       # 随仓库分发的上游代码副本
desktop/                          # Tauri v2 桌面壳
scripts/                          # 下载、门禁、构建、运维脚本
tests/                            # pytest、Playwright、前端 jsdom 冒烟
configs/ deploy/                  # 基线配置与 Kubernetes 清单
model/                            # 本地权重（不入库、禁止自动修改）
outputs/ personas/ data/ lora/    # 生成物、音色、运行数据、LoRA 产物
logs/ cache/                      # 日志与运行时缓存
docs/                             # tracked 文档、ADR、模型卡、安全/运维规范
```

### 4.3 关键入口

- Web 启动：`app/clean_launch.py:448`
- FastAPI factory：`app/integrated_app/app_server.py:804`
- CLI：`app/integrated_app/cli.py:1540`
- 引擎注册：`app/integrated_app/engine_interface.py:856`
- 训练编排：`app/integrated_app/training/trainer.py:491`
- 能力文档：`docs/ENGINE_CAPABILITIES.md:1`

### 4.4 构建、运行、测试命令

```bash
python -m pip install -e ".[dev,training]"
python app/clean_launch.py
python -m uvicorn integrated_app.app_server:create_app --app-dir app --factory --host 127.0.0.1 --port 7869 --workers 1
python app/integrated_app/cli.py --help

TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 \
  python scripts/run_python.py -m pytest tests/ -q --ignore=tests/e2e -p no:cacheprovider
python scripts/run_python.py -m ruff check .
python scripts/run_python.py -m ruff format --check .

cd tests && npm install && npm run test:frontend
python -m build --wheel
cd desktop && npm run tauri dev
cd desktop && npm run build
docker compose build
```

### 4.5 文档改动

- 新增 `docs/ENGINE_CAPABILITIES.md`，包含统一接口、7 引擎能力矩阵、目录职责、关键入口与命令。
- `README.md:231,374` 增加能力矩阵入口。
- 修正 README 水印漂移：配置默认 `security.audio_watermark_enabled=true`（`config.yaml:206`），README 不再写“默认不嵌入水印”（`README.md:249,392`）。
- `docs/README.md:28`、`docs/INDEX.md:35` 增加能力矩阵索引。
- `README.md:224,367` 补充权重清单 fail-closed 说明；`app/integrated_app/templates/tabs/help.html:303` 标注上传 API 返回 `upload_id`；`docs/SRE_RUNBOOK.md:170` 同步权重恢复校验口径。

## 五、已采用的政策选择（2026-11-29）

1. **服务暴露面：A. 保持仅回环地址（已采用）**
   - 延续当前默认，不扩大监听面；未修改 `run_server()` 的回环/认证安全网。
2. **权重完整性策略：A. 缺权威哈希清单时 fail-closed（已采用）**
   - 清单缺失、空清单或当前模型无哈希条目时失败，不再退化为体积预检；官方仓库 revision 固定仍需权威 revision 清单，本轮未做。
3. **参考音频超限策略：A. 拒绝并返回 413（已采用）**
   - 上限默认 30 秒，与 `TTSEngine` 参考音频 3~30 秒契约一致；独立上传与通用上传共用校验。
4. **独立上传 API 返回形态：A. 只返回上传 ID（已采用）**
   - `/api/upload/audio` 不再返回服务器绝对路径；生成路由只接受合法 `upload_id` 或 Persona。

### 5.1 新增改动的验证结果

```bash
TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 \
  python scripts/run_python.py -m pytest tests/test_model_checksum_policy.py -q -p no:cacheprovider
```

结果：**10 passed**。

```bash
TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 \
  python scripts/run_python.py -m pytest \
  tests/test_audio_upload_policy.py tests/test_generate_utils.py \
  tests/test_upload_cleanup.py tests/test_config_models.py \
  tests/test_generic_clone_routes.py tests/test_streaming_incremental.py \
  tests/test_streaming_reference_path.py tests/test_voxcpm2_routes.py \
  tests/test_ultimate_clone_prompt_text.py -q -p no:cacheprovider
```

结果：**136 passed, 1 skipped**；旧的两个 `C:/fake/ref.wav` 夹具已改为合法 `upload_id` + 解析器 mock，安全策略未放宽；新增损坏音频解码失败拒绝用例。新增/修改 Python 文件 ruff lint、format check 与 `git diff --check` 均通过。上一轮 checkpoint 的 156 项回归未重跑。

## 六、交付边界

- 未下载模型权重，真实模型下载与权重哈希链路**未验证**；未运行真实 GPU 训练，训练真机链路**未验证**；未生成 UI 或截图，UI 表现**未验证**。
- 未修复报告中的 P0/P1 并发问题；安全策略仅落地本报告第五节选择的权重清单、音频上限与上传 ID 三项。
- 未 commit、未 push、未修改 `model/`、`outputs/`、`data/`、`personas/`、`lora/` 等用户数据。
