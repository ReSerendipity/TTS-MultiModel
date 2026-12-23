# 验收报告：音色库 2.0 — 音色 × 四主引擎适配矩阵

- 验收对象：`/home/trae/persona-matrix-dev/changes.patch`（8 改 + 3 新增，共 11 个文件）
- 基线：`main` @ `ca53396`（仓库 `ReSerendipity/TTS-MultiModel`）
- 契约唯一事实源：`/home/trae/persona-engine-matrix-v1.md`（2026-12-23 冻结，P1=400，P2–P6 按建议）
- 验收方式：两次独立克隆（`/tmp/baseline` 干净基线、`/tmp/patched` 仅 `git apply` 补丁），未改补丁、未改源码、未 commit / 未 push
- 验收时间：2026-12-23

## 0. 结论

**有条件通过（无阻断缺陷）**

- 补丁可干净应用（`git apply --check` → `APPLY_CHECK_OK`），11 个文件全部在预期范围内。
- 契约 1–9 项逐条核对一致：端点形状 / 校验顺序 / 只读 / 四枚举聚合 / ui_entry 与能力分离 / warnings 不改 status / table 5 列未动 / 非目标守住 / matrix.json 三方一致（0 处不一致）。
- 独立复跑：新增 18 用例全过；ruff 0 问题；mypy 69 ≤ CI 基线 103 且与基线零漂移；pytest 全量 2816 passed / 2 failed，2 个失败在干净 `ca53396` 上同样失败（环境与既有平台假设，非本次引入）。
- 「条件」= 需产品/文档侧确认 3 项（详见 §5 G3、G5、G4 的契约勘误），以及 1 项测试补强建议（G1）。均不影响功能正确性。

## 1. 复现与判定域

| 项 | 命令 / 位置 | 结果 |
|---|---|---|
| 补丁可应用 | `git apply --check /home/trae/persona-matrix-dev/changes.patch` | `APPLY_CHECK_OK` |
| 实际应用 | `git apply …` | 8 个 `M` + 3 个 `??`（新增 `persona_engine_matrix.py`、`tests/test_persona_engine_matrix.py`、`docs/persona-engine-matrix-v1.md`） |
| 契约副本一致性 | `cmp docs/persona-engine-matrix-v1.md /home/trae/persona-engine-matrix-v1.md` | `DOC_IDENTICAL`（逐字节一致） |
| 基线对比仓 | `/tmp/baseline`（`ca53396`，无补丁） | 用于 §7 归因与全量对比 |

补丁涉及文件（`git diff --name-only` + `git status --porcelain`）：
`locales/{zh,zh-tw,en,ja,ko}.json`、`routes/persona.py`、`templates/tabs/persona.html`、`tests/snapshots/openapi_contract.json`、新增 `persona_engine_matrix.py`、`tests/test_persona_engine_matrix.py`、`docs/persona-engine-matrix-v1.md`。

## 2. 逐条验收

### 2.1 端点行为（清单 1）— 通过

| 检查点 | 证据 | 结论 |
|---|---|---|
| 挂在 `/api/persona` 前缀下 | `app/integrated_app/routes/persona.py:293` 装饰器 `"/{name}/engine-matrix"`；router 前缀 `routes/persona.py:46` = `APIRouter(prefix="/api/persona", …)`；OpenAPI 实测路径清单含 `['get'] /api/persona/{name}/engine-matrix` | ✅ |
| 无裸 `GET /api/persona/{name}` | OpenAPI 路径清单中 `/api/persona/{name}` 只有 `['delete']` | ✅ |
| 非法 id → 400 | 独立探针 `GET /api/persona/bad%5Cname/engine-matrix` → `400 {"status":"error","code":"VALIDATION_ERROR","message":"非法 Persona ID","status_code":400,…}` | ✅ |
| 未知音色 → 404 | `GET /api/persona/no_such_persona_xyz/engine-matrix` → `404 {"code":"PERSONA_NOT_FOUND","status_code":404,…}` | ✅ |
| 复用了 `_validate_persona_id` / `load_voice_profile` | `routes/persona.py:318`（校验）、`:331`（加载）；未另写正则（`persona.py:53` 的 `_INVALID_ID_PATTERN` 未被复制） | ✅ |
| 校验顺序 validate → load → 组装 | `routes/persona.py:318` → `:331` → `:333`，与契约 1.2 顺序一致 | ✅ |
| 顶层 5 字段 | 探针 `top_keys = ["engines","fingerprint","generated_at","name","summary"]`（无额外 `status:"ok"`） | ✅ |
| engines 定长 4、顺序固定 | `engine_len=4`，`["voxcpm2","indextts2","indextts20","breeze-tts2"]`；常量 `persona_engine_matrix.py:30` | ✅ |
| fingerprint 复用 `compute_voice_fingerprint()` | `persona_engine_matrix.py:815` 取 `profile.fingerprint`（由 `persona_manager.py:597` 的 `compute_voice_fingerprint(wav_path, txt_path, meta_path)` 生成）；探针实测 `df098c1eb0ce4023` == 直接调用 `compute_voice_fingerprint(wav,txt,meta)` 的 `df098c1eb0ce4023` | ✅ |
| generated_at | 探针 `2026-12-23T20:53:20+08:00`（秒级 + 本地时区），实现 `persona_engine_matrix.py:485-487` | ✅ |

### 2.2 只读性（清单 2）— 通过

| 检查点 | 证据 | 结论 |
|---|---|---|
| 未调用 `load_persona_embedding` / `resolve_persona_ref` / `get_engine_instance` / `engine_registry.get(` | `grep` 于 `persona_engine_matrix.py`：仅注释与文档串命中（L11-12、L59），无实际调用 | ✅ |
| 无写盘 | 模块导入仅 `os / collections.abc / dataclasses / datetime / typing` + `config / engine_interface / model_registry / voice_profile`（`persona_engine_matrix.py:16-27`）；文件系统只用 `os.path.exists`（`:598`）；探针 `pt_created = false`（请求后 `.pt` 未生成） | ✅ |
| 不加载模型权重 | 探针请求成功返回 200，`summary.policy.voxcpm2_ready=false`、`current_engine=null`，无推理 | ✅ |
| 附带说明 | 单独 `import integrated_app.engine_interface` 会拉入 torch + `engines.voxcpm2.*`，但这是**基线既有**行为（`/tmp/baseline` 同样 13 个 engines 模块 + torch），非本次引入 | 记录 |

### 2.3 判定正确性（清单 3）— 通过

| 检查点 | 证据 | 结论 |
|---|---|---|
| 逐 usage 判定再聚合 | `persona_engine_matrix.py:691-715`（逐 usage）→ `:719` `aggregate_status`（`:529-542`） | ✅ |
| 优先级 unsupported > missing_asset > usable | `_judge_engine` 先判 `not supported`（`:695`）→ 再判 `needs_txt`（`:712`）→ 否则 usable（`:715`） | ✅ |
| 聚合规则 usable > missing_asset > unknown > unsupported | `aggregate_status` `:536-542`；单测 `tests/test_persona_engine_matrix.py:143-147` 四枚举各断言一次 | ✅ |
| usages 只列正向 | `:718` `usable = [u for u in USAGE_ORDER if states[u]=="usable"]`；探针：indextts2 `usages=["clone"]`；breeze 缺 txt `usages=[]` | ✅ |
| ui_entry / ui_tabs 与能力分离 | `:749-755` 仅按 `usable` 建 `ui_entry`，`ui!="none"` 才进 `tabs`；探针 indextts2 `status=usable` 但 `ui_entry={"clone":"none"}`、`ui_tabs=[]` | ✅ |
| `missing != [] ⇔ status == missing_asset` | `:721` `missing = ["txt"] if status=="missing_asset" else []`；探针两方向均命中（有 txt 全 `[]`；缺 txt 仅 breeze `["txt"]`） | ✅ |
| consent：unverified 默认放行 + 审计 | `:553-574`；探针 `consent_unverified`（clone/ultimate）+ `consent_audit_only`（streaming）+ `consent_not_checked`（design/script），status 不变 | ✅ |
| consent：`clone_unverified_allow=false` 才拒 | 探针翻转开关后四引擎均追加 `consent_would_be_rejected`，`status` 仍为 `usable`（`consent_off` 段全 `usable`），`policy.clone_unverified_allow=false` | ✅ |
| consent 按引擎一致 | 同上：voxcpm2/indextts2/indextts20/breeze 均在 clone 追加；breeze ultimate 亦追加 | ✅ |
| warnings 不改 status | 上述探针 `status` 与开关无关 | ✅ |
| language 仅 warning | 探针 `language="ja"`：`indextts2` 无 `language_unsupported`（config.yaml:50 含 ja），`indextts20`/`breeze-tts2` 有；`status_counts.usable=4` 不变，`unknowns=[]` | ✅ |
| engine_inactive | `:625-634`；探针 `current_engine=null` 时四引擎全带 | ✅ |
| derived_cache_missing | `:594-607`（`.pt` 路径 = `dirname(wav)/{name}.pt`，与 `persona_manager.py:460` 一致）；探针 indextts2/20 + breeze 命中 | ✅（voxcpm2 例外见 G3） |
| ref_text_required | `:730-740` 与 `missing_asset` 同现；探针 breeze 缺 txt → 2 条（clone/ultimate） | ✅ |
| breeze 缺 `.txt` → missing_asset | 探针：breeze `status="missing_asset"`、`missing=["txt"]`、`usages=[]`、`note` 追加「缺 .txt…」 | ✅ |
| evidence 覆盖 5 usage | `:757` 拼接全部 usage 证据；单测 `tests/test_persona_engine_matrix.py:156-162` 断言 5 个 usage 均出现；45 条 `_ev` 引用的 `file:line` 全部可解析（脚本逐条读取校验，0 条越界） | ✅ |
| unknown 只在证据不足时出现 | `:660-689`（未注册）+ `:698-711`（冻结路由不在 `app.routes`）；探针 `unknowns=[]`、`status_counts.unknown=0` | ✅ |
| 路由漂移检测在真实 app 生效且不误报 | 真实 `create_app()` + `request.app.routes` 下四引擎无 `unknown`（说明 `_route_paths` 的 `_IncludedRouter` 展开有效，`persona_engine_matrix.py:490-517`） | ✅ |

### 2.4 UI（清单 4）— 通过

用 jsdom 加载**真实渲染**的 `/tab/persona` HTML（`create_app()` + TestClient 渲染，临时 `PERSONA_DIR` 内 3 个音色），`fetch` 按 URL 分派真实响应，结果：

| 检查点 | 证据 | 结论 |
|---|---|---|
| 每音色 4 个主引擎徽章 | 每个 `[data-persona-matrix]` 节点 `badgeCount=4`，标签 `VoxCPM2 / IndexTTS 2.5 / IndexTTS 2.0 / Breeze TTS 2`，class `pv-engine-badge usable|missing_asset` | ✅ |
| `status=usable` 且无 UI 入口 → 「仅 API」 | 同节点 `apiOnly = ["仅 API","仅 API","仅 API"]`（恰好是 indextts2/indextts20/breeze-tts2 三个）；条件 `persona.html:351`（`eng.status==='usable' && ui_tabs.length===0`） | ✅ |
| missing 可见 | 缺 txt 载荷下 breeze 徽章 class `missing_asset`，详情行含 `缺资产 | 缺失=txt` | ✅ |
| warnings 可见 | 详情行 `警告=engine_inactive,consent_unverified,ref_text_required,derived_cache_missing,…` | ✅ |
| note 可见 | 详情行含 `备注=…（契约 P4）`、`缺 .txt：clone/ultimate 的 persona-only 路径会以 400 失败（_ref.py:69-78）` | ✅ |
| 渲染入口 | `persona.html:102`（表头「适配矩阵」）、`:122`（服务端行）、`renderMatrix:342`、`refreshPersonaMatrices:361` | ✅ |
| `/api/persona/table` 仍固定 5 列 | 探针 `row_lens=[5]`、`first_row=["无转写","✅ 已固化","0.0 KB","2026-12-23 20:53","-"]`、键仍 `{records,status,total}`；`persona_manager.py:324-388` 未被补丁触碰；单测 `tests/test_persona_engine_matrix.py:313-321` 断言 `len(row)==5` | ✅ |
| 前端不依赖新增列下标 | 前端只用 `r[0]`（音色名 / matrix 属性）与 `r[4]`（转写），未引入第 6 列语义 | ✅ |

### 2.5 非目标守住（清单 5）— 通过

`git status --short | grep -E "indextts2_clone|indextts20_clone|breeze_clone|breeze_direction|vendor/|t452_"` → `NONE_TOUCHED`

- 未给 IndexTTS / Breeze 克隆页补音色下拉（四页均不在 diff）。
- `app/integrated_app/engines/breeze_tts2/vendor/` 未修改。
- `t452_*.py`（`engines/t452_install/constraints/constrained/processors/trie.py`）未修改。
- 未改 `.pt` 生成策略、未改 `load_persona_embedding`、未统一 `spec.py` 采样率（只写 `note`）、未改 OpenAI 兼容端点（只写 `note`，`persona_engine_matrix.py:81-82`）。

### 2.6 测试与门禁（清单 6）— 通过（详见 §3 数字）

| 检查点 | 证据 | 结论 |
|---|---|---|
| 四枚举 | `tests/test_persona_engine_matrix.py:143-147` | ✅ |
| consent 矩阵 | `:208-246`（默认放行 / 开关关闭 / granted 三态，逐引擎断言） | ✅ |
| ui_entry 与「仅 API」数据面 | `:105-125`（ui_entry / ui_tabs / api_only_engines）；**UI 文案无自动化断言 → G1** | ⚠ |
| breeze missing_asset | `:191-205` | ✅ |
| 400 / 404 | `:297-311` | ✅ |
| 只读 | `:273-283`（禁 `load_persona_embedding` + 断言不落 `.pt`） | ✅ |
| table 5 列 | `:313-321` | ✅ |
| 路由漂移 / 未注册 / 语言 / 派生缓存 | `:164-188`、`:261-270`、`:250-259` | ✅ |
| OpenAPI 快照只 +1 路径 | `git diff tests/snapshots/openapi_contract.json` 仅 1 个 hunk：`/api/persona/{name}/engine-matrix` → `GET`，`operationId=persona_engine_matrix_api_persona__name__engine_matrix_get`，`status_codes=["200","422"]` | ✅ |
| i18n 5 locale 键齐全 | 与基线逐 locale 对比：5 个文件各 +13 键、-0 键，键集合完全相同（`api_only`、`api_only_hint`、`engine_matrix_col`、`matrix_details`、`matrix_load_failed`、`matrix_missing_label`、`matrix_note_label`、`matrix_status_missing_asset`、`matrix_status_unknown`、`matrix_status_unsupported`、`matrix_status_usable`、`matrix_usages_label`、`matrix_warnings_label`），每个 locale 均为 980 键 | ✅ |

### 2.7 `test_breeze_runtime.py:85-91` 归因（清单 7）— 基线既有，环境/平台假设问题

- 用例：`tests/test_breeze_runtime.py:91`（`test_project_venv_used_by_default`）在 Linux 上造 `.venv-breeze/Scripts/python.exe`；实现 `app/integrated_app/breeze_runtime.py:77-80` 在非 win32 只找 `bin/python`。
- 干净基线 `/tmp/baseline`（`ca53396`，无补丁）复跑：`1 failed, 14 passed` → 同一断言失败（`assert None == PosixPath('….venv-breeze/Scripts/python.exe')`）。
- 打补丁仓同用例：同样失败。
- **判定：代码问题（既有测试的 Windows 路径假设），但属基线既有、与本次改动无关**；不是环境缺依赖，也不是补丁引入。

### 2.8 matrix.json 三方一致（清单 8）— 通过

自写校验脚本（契约 §4.2 冻结表 × 实现 `ENGINE_RULES` × `matrix.json`）：

- `matrix.json["matrix"]`（4 引擎 × 5 usage，图例 ✅/✗/⚠txt）逐格 == 契约 §4.2：0 处不符。
- `matrix.json["engines"][i]["usage_status"][u]` 的 `supported / requires_txt / ui_entry / ui_tabs / evidence(file,line)` 逐项 == `persona_engine_matrix.py` 的 `ENGINE_RULES`：0 处不符。
- `engine_order / usage_order / status_enum` 与实现常量一致；`excluded` 4 条名称与契约 §12 一致。
- `status_if_txt_present / status_if_txt_absent` 22 项全部符合实现聚合规则。
- 汇总：`issues: 0`。

## 3. 独立复跑数字（真实输出）

环境：Python 3.13.5、fastapi 0.141.1、pydantic 2.13.4、pytest 9.1.1、`TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1 MODELSCOPE_OFFLINE=1`。

| 门禁 | 命令（要点） | 实测 | 判定 |
|---|---|---|---|
| 新增单测 | `pytest tests/test_persona_engine_matrix.py -q` | **18 passed** | ✅ |
| ruff check | `ruff check app/integrated_app/ scripts/ tests/`（ruff 0.16.5） | `All checks passed!` | ✅ |
| ruff format | `ruff format --check …` | `516 files already formatted` | ✅ |
| mypy（CI 口径，仅装 mypy） | `mypy app/integrated_app/ --ignore-missing-imports --no-error-summary`，mypy **1.20.2** | 打补丁 **69** / 干净基线 **69**；CI 读 `.ci/mypy_baseline.txt` = **103** | ✅ 零漂移（口径偏差见 §4） |
| pytest 全量（打补丁） | `pytest tests/ -q --timeout=180 --ignore=tests/e2e -m "not integration and not gpu and not cuda and not vram and not benchmark and not stress" --cov=app/integrated_app --cov-branch --cov-fail-under=45` | **2 failed, 2816 passed, 69 skipped, 123 deselected**（110s）；覆盖率 **51.22%**（≥45%）；其中 `persona_engine_matrix.py` 单独测量为 **95%**（170 stmts / 6 miss / 70 branch，仅靠 18 个新用例） | ✅ |
| pytest 全量（干净基线同命令，同依赖集） | 同上，除去 `--cov` | **2796 passed / 4 failed / 69 skipped / 123 deselected**（99.87s） | 对照 |
| 增量归因 | 打补丁 − 基线（补齐 librosa 口径后）= 2816 − 2798 = **+18**，恰为新用例；失败集不因补丁增加 | ✅ |
| 仓库门禁脚本 | `check_no_hardcoded_paths.py --all`、`check_training_isolation.py`、`check_config_refs.py`、`check_declared_capabilities.py` | 依次 PASS / OK / PASS / `FAIL=0`（3 条 WARN 因本地无 `coverage.xml`） | ✅ |

打补丁全量的 2 个失败（均在干净基线同样失败）：

1. `tests/test_breeze_runtime.py::TestVenvPath::test_project_venv_used_by_default` — 基线既有 Windows 路径假设（§2.7）。
2. `tests/test_image_name_consistency.py::test_ghcr_references_use_the_name_the_workflow_pushes` — 失败信息指明仓库目录名为 `workspace/tts-multimodel-zd1c10ji` 与 `reserendipity/tts-multimodel` 不一致，属**本沙箱仓库路径**导致的环境问题；基线同失败。

## 4. 环境事实与「未跑项不算通过」

| 项 | 事实 | 处理 |
|---|---|---|
| `precheck.ps1` | 仓库内不存在该文件（`Glob` 无命中），沙箱无 `pwsh` | 按环境事实记录，非实现缺陷；改跑 `ci.yml` 等价命令 |
| mypy 版本 | CI 钉 `mypy==2.3.1`，其依赖 `ast-serialize>=0.6.0` 在本镜像无可用分发（`No matching distribution found`），无法安装 | 改用可得的 mypy 1.20.2，在**仅装 mypy** 的 venv 复跑；**同口径测基线 69 / 打补丁 69**，delta=0，结论不受影响；但绝对数值不可与 CI 的 103 直接等价比较 |
| `torch` 轮子缺陷 | `torch 2.16.0+cpu` 缺 `torch.jit.script`（`hasattr(torch.jit,'script') == False`） | `tests/test_lora_card.py`、`tests/training/test_config.py`、`tests/training/test_trainer_checkpoint.py` 收集期报错，已显式 `--ignore`；**属环境，不视为通过，也与本次改动无关** |
| 无 GPU | `integration / gpu / cuda / vram / benchmark / stress` 与 `tests/e2e` 未执行（123 deselected + e2e 忽略） | **不计入通过**；GPU 推理与端到端路径本轮无证据 |
| 未启动常驻服务 | UI 用 TestClient 渲染 + jsdom 驱动的行为断言，未做真实浏览器联调 | 记录（jsdom 覆盖徽章/仅 API/详情，已能证伪接线错误） |
| `check_declared_capabilities` WARN | 3 条 WARN 均因本地无 `coverage.xml` | 未升级为 FAIL，记录 |

## 5. 缺口清单（按严重度）

**G1（测试覆盖，建议本轮或下轮补）**：UI「仅 API」与徽章渲染无自动化断言。现有 18 个用例只到数据层（`summary.api_only_engines` / `ui_tabs`），`persona.html:342-359` 的渲染分支无 pytest/jsdom 守卫。本次验收用 jsdom 手工验证通过，但无回归保护。建议参照仓库既有 `tests/frontend/*.js`（jsdom）加一条守卫。

**G2（测试覆盖，低）**：单测只断言 `fingerprint` 匹配 `[0-9a-f]{16}`（`tests/test_persona_engine_matrix.py:81`），未断言其等于 `compute_voice_fingerprint(wav, txt, meta)`。本轮实测两者一致（`df098c1eb0ce4023`），但语义等价性无回归保护。

**G3（契约歧义，需产品确认）**：voxcpm2 的五个 usage 均**未**输出 `derived_cache_missing`（`persona_engine_matrix.py:741-746` 显式 `engine != "voxcpm2"`）。契约 §6.2 的触发条件字面是「该 usage 的 persona 路径经 `load_persona_embedding` 且 `.pt` 缺失且 VoxCPM2 未就绪」——voxcpm2 的 clone/ultimate/streaming 同样经 `resolve_persona_ref` → `load_persona_embedding`（`routes/generate/utils_render.py:463`），字面上应命中；但 §2.4 示例未列该 warning、§3.2 又写「voxcpm2 未加载 → 只写 `engine_inactive`」。实现按 §2.4/§3.2 口径取舍，理由只写在代码注释（`:741-742`），`note` 未提示。建议契约二选一并同步实现/note。

**G4（契约勘误，非实现缺陷）**：契约 §1.2 / §13#1 称「`DELETE /api/persona/{name}` 非法 id 实际返回 400」。实测**基线 `ca53396` 为 500**：`app_server.py:862` 把 TTS `ValidationError` 注册到只接 `RequestValidationError` 的 `_validation_error_handler`（`middleware/error_handler.py:344-375`），后者调用 `exc.errors()` → `AttributeError` → 500 `FATAL_ERROR`。证据：带 CSRF 复跑 `DELETE /api/persona/bad\name` → `500 {"code":"FATAL_ERROR"}`；直接调 `_validation_error_handler(TTSValidationError(...))` → `status: 500`。研发报告的 §6.1 已准确发现该基线缺陷，本端点用局部兜底（`routes/persona.py:319-330` 走 `_build_error_response`）拿到契约要求的 400，**符合 P1**；但契约正文与实际不符需勘误，且全局修复应另立工单（不在本轮范围）。

**G5（契约内部冲突，需追认）**：契约 §11.5 明确「不把矩阵接入 `persona.html` 表格页（V2）」，而本轮验收清单第 4 条要求「`persona.html` 每个音色显示 4 个主引擎徽章」。实现按验收清单执行（`persona.html:102/122/342`）。验收以清单为准判定通过，但建议在契约 §16 变更记录追认，否则后续审计会把它判为越界。

**G6（实现侧技术债，低）**：400 分支绕过全局异常处理器、直接调用私有 `_build_error_response`（`routes/persona.py:322-330`）。当前正确且不触碰核心模块；若 G4 的全局缺陷修复，此段可删。

**G7（证据精度，极低）**：个别 `evidence.line` 指向区间首行/or 注释行，例如 `routes/generate/generic/clone.py:190` 是 `def _run():`（分发逻辑在 `:195` 起）、`routes/tabs.py:101` 是注释（`frozenset` 在 `:102`）。语义无歧义，契约允许「区间请拆成多条或用 what 说明」，不构成缺陷。

**G8（测试期望与环境耦合，非本轮）**：`test_image_name_consistency.py` 依赖仓库目录名，任何非 `reserendipity/tts-multimodel` 克隆都会红；基线同红。建议提工单让该用例从 `docker-publish.yml` 或 `git remote` 推导，而非 cwd 名。

## 6. 排除项（契约 §12，一行一条，含证据）

- voicebox — 音频→音频音色转换，不实现 `TTSEngine`（文本→语音），无「音色 × 文本生成」适配面 — `app/integrated_app/engine_interface.py:948`、`app/integrated_app/routes/generate/voicebox/convert.py:6`
- step-audio-editx — 音频编辑（参考音频 + 编辑指令 → 编辑音频），不做文本→语音，路由不收 `persona_name` — `app/integrated_app/engine_interface.py:964`、`app/integrated_app/routes/generate/step_audio_editx/edit.py:4`
- SenseVoiceSmall — ASR（语音识别），用于转写/参考文本，无音色生成能力 — `config.yaml:27`、`app/integrated_app/config.py:114`
- speech_zipenhancer — 降噪/语音增强，无音色生成能力 — `config.yaml:28`、`app/integrated_app/config.py:115`

（实现侧 `summary.excluded` 固定 4 条，探针实测 4 条齐全且每条带 `evidence`。）

## 7. 本判定的局限

- 未跑 GPU / e2e / benchmark（无 GPU），因此「矩阵结论与真实推理行为一致」只在静态证据层核过，未做端到端验证。
- mypy 用 1.20.2 而非 CI 钉的 2.3.1（镜像缺 `ast-serialize`），绝对数值不可与 103 直接比较，但同口径基线对比为 0 漂移。
- UI 用 jsdom 驱动真实渲染产物 + 真实接口响应，未在真实浏览器交互（点击、滚动、多音色并发刷新）下验证。
- 未执行 `scripts/check_coverage_budget.py`（需 `coverage.xml`，本次以 `term` 报告运行）。
