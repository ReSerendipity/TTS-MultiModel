# 音色库 2.0：音色 × 四主引擎适配矩阵 — 交付报告

- 基线：`main` @ `ca53396`；契约唯一事实源：`docs/persona-engine-matrix-v1.md`（由 `/home/trae/persona-engine-matrix-v1.md` 原样复制，`cmp` 一致）。
- 端点：`GET /api/persona/{name}/engine-matrix`（只读；不加载模型、不写盘、不触发推理）。
- 配套数据：[matrix.json](matrix.json)（4 引擎 × 5 usage 的冻结矩阵与 evidence 引用）。

## 1. 改动清单

| 文件 | 改动 |
|---|---|
| `docs/persona-engine-matrix-v1.md` | 新增：冻结契约副本（逐字节一致） |
| `app/integrated_app/persona_engine_matrix.py` | 新增：冻结矩阵 `ENGINE_RULES`（:76）、四枚举聚合 `aggregate_status`（:529）、单引擎判定 `_judge_engine`（:610）、只读响应组装 `build_engine_matrix`（:780）、固定排除项（:431） |
| `app/integrated_app/routes/persona.py` | 新增端点（:292-331）：复用 `_validate_persona_id` 与 `load_voice_profile`；非法 400、未知 404；成功返回契约 5 字段 |
| `app/integrated_app/templates/tabs/persona.html` | 表格新增「适配矩阵」列（:102、:122、:733）；4 引擎徽章 +「仅 API」+ 详情（missing/warnings/note）（:249-283、:342-401） |
| `app/integrated_app/locales/{zh,zh-tw,en,ja,ko}.json` | 新增 13 个矩阵文案键（5 语种键集合一致） |
| `tests/test_persona_engine_matrix.py` | 新增 18 个单测（四枚举、consent 矩阵、仅 API、缺 txt、400/404、只读、漂移） |
| `tests/snapshots/openapi_contract.json` | 重生成：仅新增 1 条路径（operationId `persona_engine_matrix_api_persona__name__engine_matrix_get`，200/422） |

`/api/persona/table` 未改动，仍为固定 5 列 `[name, status, size, created_at, description]`（`persona_manager.py:324-388`），单测 `tests/test_persona_engine_matrix.py:286` 断言每行 `len(row)==5`。

## 2. 最终适配矩阵结论（资产齐全：`.wav` + `.txt`）

| 引擎 | clone | ultimate | design_anchor | script | streaming | 聚合 status | UI |
|---|---|---|---|---|---|---|---|
| voxcpm2 | ✅ | ✅ | ✅ | ✅ | ✅ | usable | select/datalist，`ui_tabs=["script","ultimate_clone","voice_clone","voice_design"]` |
| indextts2 | ✅（仅 `generic/clone`） | ✗ | ✗ | ✗ | ✗ | usable | `clone:"none"`，`ui_tabs=[]` → 仅 API |
| indextts20 | ✅（仅 `generic/clone`） | ✗ | ✗ | ✗ | ✗ | usable | `clone:"none"`，`ui_tabs=[]` → 仅 API |
| breeze-tts2 | ✅（需 `.txt`） | ✅（需 `.txt`） | ✗ | ✗ | ✗（HTTP 不可达） | 有 txt=usable / 缺 txt=missing_asset | `clone/ultimate:"none"`，`ui_tabs=[]` → 仅 API |

- 逐 usage 判定顺序：`unsupported > missing_asset > usable`（契约 3.2 / P5），再由 `aggregate_status` 聚合（`usable > missing_asset > unknown > unsupported`，契约 3.3）。
- `missing != [] ⇔ status == missing_asset`，当前唯一缺件为 `txt`；breeze 缺 txt 时 `usages=[]`、`missing=["txt"]`、两条 `ref_text_required` warning。
- 基线 `summary.unknowns == []`；仅当引擎未注册或契约路由在 `app.routes` 中消失时记 `unknown`（后者通过展开 FastAPI 0.141 的 `_IncludedRouter` 实现，`persona_engine_matrix.py:490`）。
- 每个引擎 `evidence` 覆盖全部 5 个 usage 的正/反证；`summary.excluded` 固定 4 条。

## 3. consent / 运行时 warning（只写 warnings、不改 status）

| 场景 | 产物 | 依据 |
|---|---|---|
| `unverified` + 开关 True | `consent_unverified`（clone/ultimate） | `voxcpm2/clone.py:112-163`、`generic/clone.py:140-166`、`breeze_tts2/clone.py:50-76`、`breeze_tts2/direction.py:52-78` |
| `unverified` + `clone_unverified_allow=False` | 追加 `consent_would_be_rejected`，status 不变 | `config_models.py:644-651` |
| streaming | `consent_audit_only`（不查开关） | `voxcpm2/streaming.py:196-208` |
| design_anchor / script | `consent_not_checked`（路由无 consent） | `voxcpm2/design.py:178-207`、`voxcpm2/script.py:178-214` |
| 无 `.pt` 且 VoxCPM2 未加载 | indextts2/20 的 clone、breeze clone/ultimate 记 `derived_cache_missing` | `persona_manager.py:512-516`、`utils_render.py:463`、`breeze_tts2/_ref.py:47` |
| 语言不在引擎列表 | `language_unsupported`（引擎级） | `engine_interface.py:751-779`、`config.yaml:38/50/65/114` |
| 当前引擎不同 | `engine_inactive`（引擎级） | `utils_engine.py:205-224` |

## 4. 测试与门禁结果（本沙箱实测）

| 项 | 命令 | 结果 |
|---|---|---|
| 新增单测 | `pytest tests/test_persona_engine_matrix.py -q` | **18 passed** |
| 关联回归 | `pytest tests/test_i18n.py tests/test_i18n_ext.py tests/test_routes_light.py tests/test_openapi_snapshot.py tests/test_persona_engine_matrix.py -q` | **57 passed** |
| 全量（CI 口径，排除 integration/gpu/vram/benchmark/stress） | `pytest tests/ -q --timeout=180 --ignore=tests/e2e ...` | **2817 passed, 1 failed, 69 skipped, 123 deselected**（87s） |
| 覆盖率 | 同上加 `--cov=app/integrated_app --cov-branch --cov-fail-under=45` | **51.15% ≥ 45%**（新模块 95%） |
| ruff | `ruff check app/integrated_app/ scripts/ tests/`；`ruff format ... --check --diff` | **全部通过**（516 文件已格式化） |
| mypy 棘轮 | `python scripts/check_mypy_ratchet.py`（干净 venv，仅装 mypy） | **通过**：基线 81，实测 69（新模块 0 错误） |
| OpenAPI 快照 | `UPDATE_OPENAPI_SNAPSHOT=1 pytest tests/test_openapi_snapshot.py` | 3 passed；快照仅 +1 路径 |
| 配置/规格/能力/路径/训练隔离/完整性 | `check_config_refs.py`、`check_engine_specs.py`、`check_declared_capabilities.py`、`check_no_hardcoded_paths.py --all`、`check_training_isolation.py`、`check_integrity_manifest_sync.py` | **全部 PASS**（engine_specs 6 项 WARN 为权重未随仓库分发的既有口径） |
| 页面渲染冒烟 | `GET /tab/persona`（HX-Request） | 200，含「适配矩阵」`data-persona-matrix="阿岚"`、`refreshPersonaMatrices`、徽章类 |

**唯一失败**：`tests/test_breeze_runtime.py:85-91` 在 Linux 上构造 `.venv-breeze/Scripts/python.exe`，而 `breeze_runtime.py:77-80` 在非 Windows 只找 `bin/python`。该用例与本次改动无关（未触碰 breeze_runtime），属既有平台假设缺陷，未在范围外修复。

## 5. 排除项（一行一条，含证据）

- voicebox — 音频→音频音色转换，不实现 TTSEngine（文本→语音），无「音色 × 文本生成」适配面 — `app/integrated_app/engine_interface.py:948`、`app/integrated_app/routes/generate/voicebox/convert.py:6`
- step-audio-editx — 音频编辑（参考音频 + 编辑指令 → 编辑音频），不做文本→语音，路由不收 `persona_name` — `app/integrated_app/engine_interface.py:964`、`app/integrated_app/routes/generate/step_audio_editx/edit.py:4`
- SenseVoiceSmall — ASR（语音识别），用于转写/参考文本，无音色生成能力 — `config.yaml:27`、`app/integrated_app/config.py:114`
- speech_zipenhancer — 降噪/语音增强，无音色生成能力 — `config.yaml:28`、`app/integrated_app/config.py:115`

## 6. 契约偏差与实现解释（按契约第 13 节）

1. **非法 id = 400（P1）**：`_validate_persona_id` 抛 TTS `ValidationError(status_code=400)`，本端点返回 400。发现基线额外缺陷：`app_server.py:862` 把 TTS `ValidationError` 注册到了 `RequestValidationError` 的处理器上，未捕获时会变 500；本端点在 `routes/persona.py:315-327` 按统一错误信封本地透传 400，未改核心模块。`routes/persona.py:310` 的「403」docstring 仍按 P1 保留，另立工单。
2. **streaming 有 UI 入口**：`voice_clone.html:515/528`、`voice_design.html:733/745` 长文本模式携带 `persona_name`，故 `ui_entry.streaming="select"`，未沿用调研的「无 UI 入口」。
3. **VoxCPM2 语言列表**：`get_metadata()` 读 `config.yaml:38`（30 语种），不手抄注册实参的 4 语种。
4. **采样率权威 = config.yaml**：`spec.py:63/64/65` 的 48000 为遗留值，indextts2/20 分别以 `config.yaml:54/69` 的 22050 为准并写入 `note`，不影响 status。
5. **breeze streaming = unsupported + note**：引擎有 `generate_streaming`（`engines/breeze_tts2/engine.py:698`）但无 HTTP 路由（`routes/tabs.py:101-102`），按 HTTP 可达性记 unsupported（P4）。
6. **OpenAI 兼容端点不计 clone**：`/v1/audio/speech` 校验 persona/授权但生成不传参考音频（`openai_api.py:1140-1148`），仅写 `note`（P6）。
7. **`persona_list` 仅注入 5 个 tab**（`routes/tabs.py:245-250`）只描述注入范围，不等于 UI 入口范围。
8. **契约示例与规则的口径**：§2.4 示例未列 voxcpm2 的 `engine_inactive` / `derived_cache_missing`；实现以 §6.2 触发条件为准——`engine_inactive` 对所有非当前引擎生效；`derived_cache_missing` 只对非 voxcpm2 的共享 persona 用法生效（voxcpm2 未就绪时请求会先被 `pre_validate` 拦下）。

## 7. V2 建议

1. 给 `indextts2_clone` / `indextts20_clone` / `breeze_clone` / `breeze_direction` 补 `persona_name` 下拉，复用 `/api/persona/list` 与 `persona_list` 注入白名单（本轮按要求不做）。
2. 在 persona 行尾增加「适配」按钮/抽屉（本轮已内联徽章 + 详情，可升级为抽屉）。
3. 为 breeze `generate_streaming` 补 HTTP 路由后再把 streaming 翻成 `usable`。
4. `openai_api._generate_voxcpm2` 真正传 `reference_audio_path`，并把音色名从 `instruction` 中剥离。
5. 修复 `app_server.py:862` 的异常处理器错配与 `routes/persona.py:310` 的 403 文档；修复 `tests/test_breeze_runtime.py:85-91` 的 Windows 路径假设。
6. 将「能力表 + UI 表」进一步收敛为单一编译产物（当前已在 `ENGINE_RULES` 同源）。

## 8. 环境限制（未跑项不当作通过）

- 仓库内**不存在** `precheck.ps1`，沙箱也无 `pwsh`；已按 `.github/workflows/ci.yml` 的 lint/test 作业逐项执行等价命令（ruff、mypy ratchet、pytest、配置/规格/能力/路径/训练隔离/完整性门禁）。
- 运行时 Python 为 3.13（门禁锚定 3.12）；mypy 固定版 2.3.1 依赖 `ast-serialize` 在本镜像不可用，改用 1.20.2 在**仅装 mypy 的干净 venv**复现 ratchet（69 ≤ 81 通过）。装齐项目依赖的 venv 因 `aiofiles`/`yaml` stub 缺失会多出 14 条非代码差异错误，未用于门禁结论。
- 完整 `requirements.txt` 因 `funasr → editdistance` 源码构建失败；已安装除 ASR/whisper 外的运行时依赖，相关用例按 skipif 跳过（69 skipped）。
- `torch` CPU 轮子缺 `torch.jit.script`，导致 `tests/test_lora_card.py`、`tests/training/test_trainer_checkpoint.py`、`tests/training/test_config.py` 收集失败，已从全量命令中显式排除；这 3 个文件与本次改动无关。
- 无 GPU：`integration/gpu/cuda/vram/benchmark/stress` 与 `tests/e2e` 未运行（123 deselected + 1 ignored），不能视为通过。
- 未启动常驻服务，UI 仅做 TestClient 渲染冒烟；未做真实浏览器交互验证。
