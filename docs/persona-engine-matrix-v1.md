# 音色 × 四主引擎适配矩阵 v1（契约冻结稿）

> **状态**：v1.0 已冻结（2026-12-23 用户确认：P1=400，P2–P6 按建议）；v1.2 增量（2026-12-25）补齐 4 个克隆/导演页的已保存音色入口
> **基线**：`main` @ `ca53396`；v1.2 增量基于 `bc3ce98`
> **端点**：`GET /api/persona/{name}/engine-matrix`
> **范围**：只覆盖 4 个主 TTS 引擎 —— `voxcpm2` / `indextts2` / `indextts20` / `breeze-tts2`
> **文档职责**：定义「单个已保存音色 × 四主引擎」的只读适配判定；不含源码实现、不改测试。

---

## 0. 一句话定义

> 给定音色库里的一个音色名，回答「四个主引擎分别能不能、以哪些用法、用哪个 UI 入口，消费这个已保存音色」，并给出 `file:line` 级证据；**不加载模型、不触发推理、不写盘**。

---

## 1. 端点契约

### 1.1 方法与路径

| 项 | 值 | 依据 |
|---|---|---|
| 方法 | `GET` | 只读查询，无副作用 |
| 路径 | `/api/persona/{name}/engine-matrix` | 挂在既有 persona 路由前缀下 |
| 前缀来源 | `APIRouter(prefix="/api/persona", tags=["persona"])` | `app/integrated_app/routes/persona.py:46` |
| 鉴权 | 无额外鉴权（与 `/api/persona/table`、`/api/persona/list` 同级） | `routes/persona.py:228-288` |
| 注册位置 | 与 `/table`、`/list`、`/bundle/*` 同文件；路径为两段，不会与它们互相遮蔽 | `routes/persona.py:228`、`:257`、`:334`、`:341` |

**禁止**新增裸 `GET /api/persona/{name}`（单段）—— 会与既有/未来路由产生歧义；本轮只允许两段式 `/{name}/engine-matrix`。

### 1.2 校验顺序与错误码（实现必须严格按此顺序）

```
1) _validate_persona_id(name)            # 复用，禁止复制正则
      非法 → TTSValidationError          # 实际 HTTP 400（见下方「口径差异」）
2) profile = load_voice_profile(name)    # 复用，只读资产层
      None → PersonaNotFoundError        # HTTP 404
3) 组装 engines[] / summary（纯内存 + 少量 os.stat / os.path.exists）
```

- 第 1 步必须复用 `routes/persona.py:56-68` 的 `_validate_persona_id` 与 `routes/persona.py:53` 的 `_INVALID_ID_PATTERN`，不得另写正则（否则与 `DELETE /api/persona/{name}` 的口径漂移）。
- 第 2 步必须复用 `persona_manager.load_voice_profile()`（`app/integrated_app/persona_manager.py:548-598`），它内部用 `resolve_bare_in_dir` 做目录包含校验（`:566-571`），`.wav` 不存在时返回 `None`（`:572-573`）。
- 未知音色抛 `PersonaNotFoundError`（`app/integrated_app/exceptions.py:139-164`，`status_code=404`）。

**⚠️ 口径差异（必须由决策点 P1 确认）**：用户口径要求「非法 403」。但 `_validate_persona_id` 抛的是 `exceptions.ValidationError`，其 `status_code=400`（`exceptions.py:326-352`），并由 `TTSError` 处理器原样透传（`middleware/error_handler.py:258-264`）。即 **`DELETE /api/persona/{name}` 的实际返回码是 400**，而它的 docstring 写的是 403（`routes/persona.py:310` 声明 vs 实际行为）。本契约冻结建议：与新端点保持一致 → **400**，并把 403 口径的偏差写进 P1 决策点。

### 1.3 只读约束（硬性，违反即视为实现缺陷）

| 允许 | 禁止 | 原因 |
|---|---|---|
| `load_voice_profile()` | `load_persona_embedding()` | 后者三层缓存未命中时会要求 VoxCPM2 已加载，否则抛 `EngineNotLoadedError`；成功分支还会落盘 `.pt`（`persona_manager.py:512-545`） |
| `compute_voice_fingerprint()` | `resolve_persona_ref()` | 后者内部先调 `load_persona_embedding()`（`routes/generate/utils_render.py:463`） |
| `os.stat` / `os.path.exists` / `registry.current_engine` / `registry.is_voxcpm_ready()` / `engine_registry.is_registered()` / `get_metadata()` | `registry.get_engine_instance()`、`engine_registry.get()`、任何 `generate_*` 调用 | 前者只读状态位；后三者会懒导入/实例化引擎（`engine_interface.py:43-73` 的能力探测依赖类对象），可能拉起重依赖 |

补充：`engine_registry.get_metadata()` 的权威来源是 `config.yaml` 的 `models.engines.*`（`engine_interface.py:751-779`：`spec = _mr.get_engine_spec(name)`），注册实参只是兜底。故本契约的「引擎语言列表 / 采样率」一律以 `get_metadata()` 为唯一读取口径，不手抄常量。

---

## 2. 响应 schema

### 2.1 顶层（成功 = HTTP 200）

| 字段 | 类型 | 必填 | 取值 / 缺省 | 说明 |
|---|---|---|---|---|
| `name` | `string` | 是 | 请求路径中的音色名（原样回显，不做 basename 改写） | 与 `VoiceProfile.name` 一致（`persona_manager.py:587`） |
| `fingerprint` | `string` | 是 | 16 位小写十六进制；**200 响应中恒非空** | 必须等于 `compute_voice_fingerprint(wav, txt, meta)`（`voice_profile.py:126-157`）；算法 = `sha256("basename:size:mtime_ns" × N)[:16]` |
| `generated_at` | `string` | 是 | ISO 8601 含本地时区偏移，秒级，例 `2026-12-23T21:04:05+08:00` | 响应生成时刻，非缓存时刻 |
| `engines` | `array<object>` | 是 | 定长 4，**顺序固定**：`voxcpm2` → `indextts2` → `indextts20` → `breeze-tts2` | 见 2.2 |
| `summary` | `object` | 是 | 见 2.3 | 聚合与排除项 |

错误响应沿用全仓统一错误信封（`{status:"error", code, message, status_code}`，`middleware/error_handler.py:105-110`），**不返回**上述 5 字段。成功响应**不额外**塞 `status:"ok"`（与 `/api/persona/table` 的 `status:"ok"` 风格不同，这是本轮刻意的 5 字段收口；如需统一见 P2 说明）。

### 2.2 `engines[]` 每项

| 字段 | 类型 | 必填 | 取值 / 缺省 | 语义 |
|---|---|---|---|---|
| `engine` | `string` | 是 | `voxcpm2` / `indextts2` / `indextts20` / `breeze-tts2` | 注册名（`engine_interface.py:882`、`:923`、`:937`、`:985`） |
| `display_name` | `string` | 是 | 取自 `get_metadata().display_name` | 例 `IndexTTS 2.5`（`config.yaml:46`） |
| `status` | `string` | 是 | `usable` / `missing_asset` / `unsupported` / `unknown` | **引擎/路由层**能否消费该音色（不含 UI 判断），见第 3 节 |
| `usages` | `array<string>` | 是 | 子集：`clone` / `ultimate` / `design_anchor` / `script` / `streaming`；顺序固定按此枚举序 | **本次真正可消费**的用法（= status 为 usable 的用法）；空数组表示无 |
| `ui_entry` | `object<string,string>` | 是 | 键 = `usages` 中的用法；值 = `select` / `datalist` / `none`；无可用用法时 `{}` | 当前页面是否有「选已保存音色」入口，见第 5 节 |
| `ui_tabs` | `array<string>` | 是 | tab id（`routes/tabs.py:56-78` 的 key），去重升序；无入口时 `[]` | 与 `ui_entry` 联动 |
| `missing` | `array<string>` | 是 | `[]` 或 `["txt"]`（当前唯一可能值） | **不变量**：`missing != [] ⇔ status == "missing_asset"` |
| `warnings` | `array<object>` | 是 | 元素 `{code, message, usage?}`；无则 `[]` | 见第 6/7 节 |
| `evidence` | `array<object>` | 是 | 元素 `{file, line, what, usage?}`；**至少 1 条**，覆盖每个 usage 的正/反证 | 见 6.3 |
| `note` | `string` | 是 | 可为 `""` | 人类可读补充（规格漂移、API-only、运行时陷阱） |

**为什么 `usages` 只列正向**：`status`/`missing`/`warnings` 已能表达「为何某些用法不可用」；把负向用法塞进 `usages` 会让「该引擎真正消费该音色的用法」这一语义失真。负向明细写进 `note` 与 `warnings[].usage`。

### 2.3 `summary`

| 字段 | 类型 | 说明 |
|---|---|---|
| `engines_total` | `int` | 恒为 `4` |
| `status_counts` | `object<int>` | 四键齐全：`usable` / `missing_asset` / `unsupported` / `unknown` |
| `ui_ready_engines` | `array<string>` | `ui_tabs` 非空的引擎（升序） |
| `api_only_engines` | `array<string>` | 有可用 usage 但 `ui_tabs` 为空的引擎（升序） |
| `warning_count` | `int` | 四引擎 `warnings` 总条数 |
| `policy` | `object` | `{clone_unverified_allow, current_engine, voxcpm2_ready}`：本次判定所依据的运行时开关（`config_models.py:644-651`） |
| `excluded` | `array<object>` | 范围外实体，元素 `{name, kind, reason, evidence:[{file,line,what}]}`，见第 12 节 |
| `unknowns` | `array<object>` | 元素 `{engine, usage, reason, verify}`；无则 `[]` |

### 2.4 示例（音色已有 `.wav` + `.txt`，`consent_state=unverified`，`metadata.language="zh"`，当前引擎 `breeze-tts2`，无 `.pt`）

```json
{
  "name": "阿岚",
  "fingerprint": "3f9c1a77b0d24e51",
  "generated_at": "2026-12-23T21:04:05+08:00",
  "engines": [
    {
      "engine": "voxcpm2",
      "display_name": "VoxCPM2",
      "status": "usable",
      "usages": ["clone", "ultimate", "design_anchor", "script", "streaming"],
      "ui_entry": {
        "clone": "select",
        "ultimate": "select",
        "design_anchor": "select",
        "script": "datalist",
        "streaming": "select"
      },
      "ui_tabs": ["script", "ultimate_clone", "voice_clone", "voice_design"],
      "missing": [],
      "warnings": [
        {"code": "consent_unverified", "message": "音色未声明授权（unverified）：clone/ultimate 放行但审计（security.clone_unverified_allow=true）", "usage": "clone"},
        {"code": "consent_unverified", "message": "…", "usage": "ultimate"},
        {"code": "consent_audit_only", "message": "streaming 仅审计授权状态，不受 clone_unverified_allow 约束", "usage": "streaming"},
        {"code": "consent_not_checked", "message": "design_anchor 路由不做任何 consent 检查", "usage": "design_anchor"},
        {"code": "consent_not_checked", "message": "script 路由不做任何 consent 检查", "usage": "script"}
      ],
      "evidence": [
        {"file": "app/integrated_app/routes/generate/voxcpm2/clone.py", "line": 254, "what": "persona_name 回退解析为参考 wav", "usage": "clone"},
        {"file": "app/integrated_app/routes/generate/voxcpm2/design.py", "line": 178, "what": "设计页可选 persona 作为锚点", "usage": "design_anchor"},
        {"file": "app/integrated_app/routes/generate/voxcpm2/streaming.py", "line": 596, "what": "streaming 统一 persona 加载", "usage": "streaming"}
      ],
      "note": "采样率以 config.yaml:42（48000）为准；spec.py:63 与之一致。"
    },
    {
      "engine": "indextts2",
      "display_name": "IndexTTS 2.5",
      "status": "usable",
      "usages": ["clone"],
      "ui_entry": {"clone": "select"},
      "ui_tabs": ["indextts2_clone"],
      "missing": [],
      "warnings": [
        {"code": "engine_inactive", "message": "当前激活引擎为 breeze-tts2；该用法需 current_engine == indextts2", "usage": "clone"},
        {"code": "derived_cache_missing", "message": "无 阿岚.pt 且 VoxCPM2 未加载：首个克隆请求会以 400 EngineNotLoadedError 失败", "usage": "clone"}
      ],
      "evidence": [
        {"file": "app/integrated_app/routes/generate/indextts2/synthesize.py", "line": 192, "what": "indextts2 收 persona_name 形参", "usage": "clone"},
        {"file": "app/integrated_app/routes/generate/indextts2/synthesize.py", "line": 342, "what": "上传缺省时 persona_name 解析为参考 wav", "usage": "clone"},
        {"file": "app/integrated_app/templates/tabs/indextts2_clone.html", "line": 25, "what": "克隆页提供已保存音色下拉", "usage": "clone"}
      ],
      "note": "克隆页已提供已保存音色下拉（indextts2_clone.html:25）；/api/generate/indextts2 收 persona_name 并在上传缺省时解析为参考音频（synthesize.py:192,342）。"
    }
  ],
  "summary": {
    "engines_total": 4,
    "status_counts": {"usable": 4, "missing_asset": 0, "unsupported": 0, "unknown": 0},
    "ui_ready_engines": ["breeze-tts2", "indextts2", "indextts20", "voxcpm2"],
    "api_only_engines": [],
    "warning_count": 12,
    "policy": {"clone_unverified_allow": true, "current_engine": "breeze-tts2", "voxcpm2_ready": false},
    "excluded": [],
    "unknowns": []
  }
}
```

> 示例仅示意结构，字段条数不必与真实响应对齐。

---

## 3. `status` 四枚举

### 3.1 定义（**只描述引擎/路由层，不描述 UI，不描述模型是否已加载**）

| 值 | 定义 | 典型触发 |
|---|---|---|
| `usable` | 至少一种 `usage` 在引擎/路由层能真正消费该已保存音色 | `voxcpm2` 的 5 种用法 |
| `missing_asset` | 有消费入口，但该用法**persona-only** 路径所必需的资产缺失（当前仅 `txt`） | `breeze-tts2` 且音色无 `.txt` |
| `unsupported` | 该引擎的所有 usage 在引擎/路由层都不存在消费入口（无方法 / 方法抛 `NotImplementedError` / 无路由 / 路由不收 `persona_name`） | `indextts2` 的 script/streaming |
| `unknown` | 只读静态证据**不足以**判定（注册缺失、路由漂移），禁止猜测 | 见第 8 节 |

### 3.2 单用法判定顺序（优先级：`unsupported` > `missing_asset` > `usable`）

```
for usage in [clone, ultimate, design_anchor, script, streaming]:
    if not FROZEN[engine][usage].supported:      -> unsupported   # 能力/路由层不支持
    elif FROZEN[engine][usage].needs_txt and not profile.reference_text:
                                                 -> missing_asset, missing += ["txt"]
    else:                                        -> usable
```

**为什么 `unsupported` 优先于 `missing_asset`**：能力是静态属性、资产是运行时数据。若某用法在该引擎根本不存在入口，那么「缺不缺 `.txt`」毫无意义；先报资产缺失会误导用户去补一个永远用不上的资产。

**为什么 `missing_asset` 优先于 `usable`**：`missing_asset` 只用于「persona-only 路径缺件即硬失败」的场景（`breeze` 的 clone/ultimate 在缺转写时返回 400：`routes/generate/breeze_tts2/_ref.py:69-78`；引擎侧同样强制：`engines/breeze_tts2/engine.py:723`）。

**「引擎未加载」不参与 status**：`voxcpm2` 未加载时 clone 会返回 400 `EngineNotLoadedError`（`routes/generate/utils_engine.py:229-231`），这是运行时状态而非适配结论；只写 `warnings`（`engine_inactive`）。同理「当前激活的是 2.5 而页面要求 2.0」也只看 warning。

### 3.3 引擎级聚合规则（唯一 status 的推导）

```
if usages != []:                                  status = usable
elif any(usage 因资产缺失被拦):                    status = missing_asset
elif any(usage 判定为 unknown):                    status = unknown
else:                                             status = unsupported
```

确定性保证：先算 5 个 usage 的单用法状态，再聚合，不允许实现里直接对引擎写死结论。

### 3.4 如何避免 IndexTTS 2.5 / 2.0 混淆（本契约的硬性要求）

1. **两条独立条目**：`indextts2` 与 `indextts20` 各占 `engines[]` 一项，不得合并。
2. **禁止用「引擎已加载」判定版本**：2.5 与 2.0 共用同一引擎对象槽位，`registry.indextts2_engine is None` 只能判「有没有 IndexTTS」，判不出版本（`routes/generate/utils_engine.py:207-209` 的注释即为此坑）。
3. **必须显式比对 `registry.current_engine`**：只有 `current_engine == "indextts2"`（或 `"indextts20"`）时才认为该条目可达；否则写 `warning.code = engine_inactive`（不会把 status 降级）。
4. **版本闸门只影响页面，不影响矩阵**：`expected_engine` 与当前引擎不一致时请求被拒（`routes/generate/indextts2/synthesize.py:123-135`、`:290-292`），页面已各自声明版本（`indextts2_clone.html:9` = `indextts2`；`indextts20_clone.html:12` = `indextts20`）。矩阵只按注册名逐条陈述，不推断「用户此刻在哪个页面」。
5. **UI 入口不得互相借光**：两页都只有 `ref_audio` 上传（`indextts2_clone.html:23-25`、`indextts20_clone.html` 同构），故两条的 `ui_entry.clone` 均为 `none`、`ui_tabs` 均为 `[]`。

---

## 4. `usages`

### 4.1 枚举定义

| usage | 定义（必须真正消费已保存音色） |
|---|---|
| `clone` | 文本 + 该音色参考音频 → 单说话人零样本克隆 |
| `ultimate` | 文本 + 参考音频 + 精细参数/风格指令（极致克隆 / Breeze Voice Direction） |
| `design_anchor` | 以已保存音色作为「声音设计」的参考锚点（设计页 saved 面板） |
| `script` | 多角色剧本中把角色名映射到已保存音色 |
| `streaming` | 流式合成中以已保存音色为参考 |

### 4.2 冻结结论矩阵

图例：`✅` = usable；`✗` = unsupported；`⚠txt` = 有入口但缺 `.txt` 时 `missing_asset`。

| 引擎 | clone | ultimate | design_anchor | script | streaming |
|---|---|---|---|---|---|
| `voxcpm2` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `indextts2` | ✅（仅 `generic/clone`） | ✗ | ✗ | ✗ | ✗ |
| `indextts20` | ✅（仅 `generic/clone`） | ✗ | ✗ | ✗ | ✗ |
| `breeze-tts2` | ⚠txt | ⚠txt | ✗ | ✗ | ✗ |

### 4.3 逐条证据（实现时直接落进 `evidence`）

**voxcpm2**

| usage | 路由 | 关键行 |
|---|---|---|
| clone | `POST /api/generate/voxcpm_clone` | 路由 `routes/generate/voxcpm2/clone.py:166-171`；`persona_name` 形参 `:176`；回退解析 `:254-256` |
| ultimate | `POST /api/generate/voxcpm_ultimate` | 路由 `:310-320`；回退解析 `:394-400` |
| design_anchor | `POST /api/generate/voxcpm_design` | 路由 `:83-92`；persona 锚点 `:178-207`；`ref_audio_path` 下传 `:225` |
| script | `POST /api/generate/voxcpm_script` | 路由 `routes/generate/voxcpm2/script.py:98-112`；`persona_names` 解析 `:178-214`；`speaker_map` 固定 `{"engine": "voxcpm2"}` `:188` |
| streaming | `POST /api/generate/{streaming_sse,streaming,streaming_audio}` | 路由 `routes/generate/voxcpm2/streaming.py:514-523`、`:757-766`、`:910-918`；统一 persona 加载 `:161-221`；SSE 调用 `:596` |

**indextts2 / indextts20**

| usage | 结论 | 证据 |
|---|---|---|
| clone | ✅ 仅 `POST /api/generate/generic/clone` | 端点收 `persona_name`：`routes/generate/generic/clone.py:106`；解析参考：`:179-182`；分发到 `current.generate_voice_clone`：`:190-206`；引擎实现 `engines/indextts2_engine.py:1353-1398` |
| ultimate | ✗ | IndexTTS 无 `generate_ultimate_clone`；`ControllableTTSEngine` 能力探测只返回 `controllable=False`（`routes/generate/engine_discovery.py:43-73`） |
| design_anchor | ✗ | `generate_voice_design` 显式抛 `NotImplementedError`（`engines/indextts2_engine.py:1330-1351`） |
| script | ✗ | `generate_script` 显式抛 `NotImplementedError`（`:1400-1421`） |
| streaming | ✗ | `generate_streaming` 显式抛 `NotImplementedError`（`:1423-1442`）；`supported_features` 不含 streaming（`config.yaml:53`） |

**breeze-tts2**

| usage | 结论 | 证据 |
|---|---|---|
| clone | ⚠txt | `POST /api/generate/breeze_clone` 收 `persona_name`（`routes/generate/breeze_tts2/clone.py:32`）、无上传时生效（`:89`）；转写缺失即 400（`_ref.py:69-78`）；引擎侧硬校验「有参考音频就必须有转写」（`engines/breeze_tts2/engine.py:450-455`），clone 入口 `:603-638` |
| ultimate | ⚠txt | `POST /api/generate/breeze_direction` 收 `persona_name`（`direction.py:33`）→ `generate_ultimate_clone`（`:102-109`）；`instruction` 为运行时输入、非音色资产（`:80-81`）；转写必填由引擎强制（`engines/breeze_tts2/engine.py:661-667`） |
| design_anchor | ✗ | `POST /api/generate/breeze_design` 形参无 `persona_name`（`design.py:25-36`），`generate_voice_design` 无参考音频机制（`engines/breeze_tts2/engine.py:567`） |
| script | ✗ | 无 breeze script 路由（`routes/tabs.py:101-102` 仅 design/clone/direction） |
| streaming | ✗（HTTP 不可达） | 引擎方法存在（`engines/breeze_tts2/engine.py:698`），但无任何 HTTP 路由；按「status 以 HTTP 可达为准」记 unsupported，`note` 注明引擎侧已具备 |

### 4.4 刻意排除在枚举之外的用法

- `prompt_continue`（`POST /api/generate/voxcpm_prompt_continue`，`routes/generate/voxcpm2/clone.py:455-470`）**不收 `persona_name`**，只收 `prompt_wav` + `prompt_text`，因此不属于「消费已保存音色」，不进 `usages` 枚举。
- OpenAI 兼容端点 `/v1/audio/speech`：虽然会校验 `voice` 是否为已保存音色并做授权检查（`openai_api.py:831-859`），但实际生成时**未传参考音频**（`:1145-1149` 仅传 `text/instruction/normalize`），音色名被当成 `instruction` 文本使用（`:1139-1142`）。因此**不**计入 `clone`，只写 `note`。（见 P6）

---

## 5. `ui_entry` / `ui_tabs`

### 5.1 定义（与「引擎/路由层能力」严格分离）

- `ui_entry[usage]`：当前 Web 界面是否有「选已保存音色」的入口。
  - `select`：下拉框直接选中已保存音色
  - `datalist`：文本框 + `datalist` 候选（自由文本，可留空）
  - `none`：页面无入口（能力可能存在，但只能走 API）
- `ui_tabs`：上述入口所在的 tab id 集合，去重升序。tab id 全集见 `routes/tabs.py:56-78`，`persona_list` 在 9 个 tab 注入（`routes/tabs.py:245-257`，v1.2 新增 4 个克隆/导演页）。

**不变量**：`ui_tabs == [] ⇔ ui_entry 全为 none 或 ui_entry == {}`；`ui_tabs` 中的每个 tab 至少对应一个 `select`/`datalist`。

### 5.2 当前取值（v1.2，2026-12-25）

| 引擎 | ui_entry | ui_tabs | 证据 |
|---|---|---|---|
| `voxcpm2` | `clone: select`、`ultimate: select`、`design_anchor: select`、`script: datalist`、`streaming: select` | `["script","ultimate_clone","voice_clone","voice_design"]` | `voice_clone.html:57-65`（select `persona_name`）；`ultimate_clone.html:57-65`；`voice_design.html:83-94`（`vd-tab-saved` 面板内 select）；`script.html:54-60`（text + datalist）；streaming 入口：`voice_clone.html:515` + `:528`、`voice_design.html:733` + `:745`（长文本模式复用 `/api/generate/streaming_sse` 并携带 `persona_name`） |
| `indextts2` | `clone: select` | `["indextts2_clone"]` | `indextts2_clone.html:25` 提供 `persona_name` 下拉；`synthesize.py:192,342` 接收并在上传缺省时解析为参考 wav |
| `indextts20` | `clone: select` | `["indextts20_clone"]` | `indextts20_clone.html:28` 独立模板提供下拉；与 2.5 共用 `/api/generate/indextts2`（`expected_engine=indextts20` 版本闸门） |
| `breeze-tts2` | `clone: select`、`ultimate: select` | `["breeze_clone","breeze_direction"]` | `breeze_clone.html:22` 与 `breeze_direction.html:21` 提供下拉；`persona_name` 自动读取 `.txt` 转写 |

> **注意（v1.0 调研结论的历史更正）**：v1.0 时 `persona_list` 只注入 5 个 tab，V2 已补入 4 个克隆/导演页；`streaming` 在 `voice_clone` / `voice_design` 长文本模式携带 `persona_name` 调 `/api/generate/streaming_sse`，故仍为 `select`。

### 5.3 UI 侧建议结构（v1.2 已落地）

```json
{
  "tab_id": "voice_clone",
  "engine": "voxcpm2",
  "usages": ["clone", "streaming"],
  "control": "select",
  "field_name": "persona_name",
  "endpoints": ["/api/generate/voxcpm_clone", "/api/generate/streaming_sse"]
}
```

建议实现方把上表编译成常量表（与第 4.2 节同一份数据），避免「能力表」和「UI 表」各写一遍导致漂移。

---

## 6. `missing` / `warnings` / `evidence` / `note` 填充规则

### 6.1 不变量（测试必须断言）

1. `missing != [] ⇔ status == "missing_asset"`。
2. `missing` 只允许 `"txt"`（`wav` 缺失由 404 兜底，不会出现在 200 响应里；`pt` 属派生缓存，只进 warnings）。
3. `usages` 中每个元素都必须在 `ui_entry` 里有键。
4. `warnings[].usage`（若存在）必须是 `usages` 之外的用法或携带 `consent_*`/`derived_cache_missing` 等用法级说明；同一 `code` 可按 usage 重复出现。
5. `evidence` 至少 1 条，且必须能支撑 `status`（正向：存在消费入口；反向：无入口/抛错）。

### 6.2 `warnings[].code` 目录（运行时可判定，本轮必须实现）

| code | 粒度 | 触发条件 | 是否改 status | 依据 |
|---|---|---|---|---|
| `consent_unverified` | usage | `profile.consent_state == "unverified"` 且该 usage 有 consent 逻辑 | 否 | `persona_metadata.py:45-55`；`persona_manager.py:391-408` |
| `consent_would_be_rejected` | usage | 同上 + `security.clone_unverified_allow == false` | 否 | `config_models.py:644-651`；`voxcpm2/clone.py:149-155` |
| `consent_audit_only` | usage | streaming：仅审计、不查开关 | 否 | `voxcpm2/streaming.py:196-208` |
| `consent_not_checked` | usage | design_anchor / script：路由完全无 consent 处理 | 否 | `voxcpm2/design.py:178-207`；`voxcpm2/script.py:178-214` |
| `language_unsupported` | engine | `profile.language ∉ get_metadata().languages` | 否 | `persona_manager.py:593`（只读入不校验）；`engine_interface.py:751-779` |
| `engine_inactive` | engine | `registry.current_engine != engine` | 否 | `routes/generate/utils_engine.py:205-224` |
| `derived_cache_missing` | usage | 该 usage 的 persona 路径经 `load_persona_embedding`，且 `{name}.pt` 不存在且 `registry.is_voxcpm_ready() == False` | 否 | `persona_manager.py:512-516`；`routes/generate/utils_render.py:463`；`breeze_tts2/_ref.py:47` |
| `ref_text_required` | usage | breeze clone/ultimate 且 `profile.reference_text` 为空（与 `missing_asset` 同时出现） | 否（status 已由 missing_asset 表达） | `breeze_tts2/_ref.py:69-78`；`engines/breeze_tts2/engine.py:450-455`、`:661-667` |

### 6.3 `evidence` 元素结构

```json
{"file": "app/integrated_app/routes/generate/voxcpm2/clone.py", "line": 254, "what": "persona_name 回退解析为参考 wav", "usage": "clone"}
```

- `file`：仓库相对路径（不含前导 `./`）。
- `line`：单行行号（区间请拆成多条或用 `what` 说明）。
- `what`：一句话结论，不写猜测。
- `usage`：可选；引擎级结论（如语言、注册）留空。

### 6.4 `note` 填写规则

只允许写三类内容，且必须附证据或指向本契约：
1. 规格漂移（如 `spec.py:63-65` 的 `indextts2/indextts20` 采样率 48000 与权威 `config.yaml:54`、`:69` 的 22050 不一致；以 config 为准，见 `engine_interface.py:751-779` 与 `tests/test_engine_sample_rate_consistency.py:6-16`）。
2. API-only / 引擎有方法但无路由（breeze streaming）。
3. 已知运行时陷阱（`.pt` 缺失 → 首次调用 400）。

**不得**在 `note` 里写「应该支持」「建议支持」等非事实内容（那属于第 11 节 V2 建议）。

---

## 7. consent 与 language 的 warning 规则

### 7.1 consent：**按 usage 粒度**（必须与运行时逐路由行为一致）

| 引擎 | usage | 运行时行为 | 契约产物 |
|---|---|---|---|
| `voxcpm2` | clone | `unverified` 时读开关；`false` 则 400 拒绝，`true` 放行 + 审计 WARN | `consent_unverified`（+ `consent_would_be_rejected`） |
| `voxcpm2` | ultimate | 同 clone（同一 `_check_clone_consent`） | 同上 |
| `voxcpm2` | streaming | 恒定放行，仅审计；**不查开关** | `consent_audit_only` |
| `voxcpm2` | design_anchor / script | 完全无 consent 处理 | `consent_not_checked` |
| `indextts2` / `indextts20` | clone | `generic/clone` 采用同款开关门禁（`generic/clone.py:140-166`） | `consent_unverified`（+ `consent_would_be_rejected`） |
| `breeze-tts2` | clone / ultimate | 同款开关门禁（`breeze_tts2/clone.py:50-76`、`direction.py:52-78`） | 同上 |

关键约束：**`unverified` 默认放行 + 审计，只有 `security.clone_unverified_allow=false` 才拒**（默认 `True`，`config_models.py:644-651`）；无论哪种情况都**只写 warnings、不改 status**。

不一致点（不得在矩阵里"美化"）：`/api/generate/indextts2` 只对**上传的** `ref_audio` 校验 `has_consent`（`indextts2/synthesize.py:270-274`），不存在 persona 分支的 unverified 放行/审计逻辑；由于该端点根本不收 `persona_name`，矩阵不对它产生 consent warning。

### 7.2 language：**按引擎粒度**

- 判定：`profile.language`（来自 `metadata.language`，缺省 `"zh"`，`persona_manager.py:593`、`persona_metadata.py:94`）是否 ∈ `get_metadata(engine)["languages"]`。
- 语言列表**只从** `get_metadata()` 取（权威 = `config.yaml`）：`voxcpm2` 30 语种（`config.yaml:38`）、`indextts2` zh/en/ja/es/ar（`:50`）、`indextts20` zh/en（`:65`）、`breeze-tts2` zh/en（`:114`）。
- 不在列表 → `language_unsupported`，**不改 status**。
- 运行时佐证「语言不构成硬门禁」：IndexTTS 遇到不支持语言只 `WARN` 并回退 `Auto`（`engines/indextts2_engine.py:959-973`）；`metadata.language` 全仓无校验（唯一读取点 `persona_manager.py:593`）。
- 若 `get_metadata()` 抛错/返回空（精简分发、单测隔离，`engine_interface.py:777-779` 的兜底分支），该字段退化为 `unknown` 占位 → 见第 8 节，不得回落到手抄常量。

---

## 8. `unknown` 的判定与验证方式

`unknown` 只在**只读证据不足**时出现，绝不用来表达「我不确定但大概能用」。

| 判定条件 | 输出 | 验证方式（写进 `summary.unknowns[].verify`） |
|---|---|---|
| `engine_registry.is_registered(engine) == False` | 该引擎 `status = unknown`，`usages = []` | 查 `/api/engines/list`（`routes/generate/engine_discovery.py:121-157`）；若 `hidden_engines` 命中，说明被商用许可过滤（`licensing.filter_engine_ids`），改查 `commercial_mode` 开关 |
| `get_metadata()` 无 `languages` / 返回空（config 不可用） | `status` 不变，language 判定记为 unknown | 运行 `python -c "from integrated_app.model_registry import load_engine_specs_from_config as f; f()"` 后重查；或看启动日志 `[ModelRegistry] 已从配置加载 N 个引擎规格` |
| 冻结表（4.2）中的路由在 `app.routes` 中已不存在（契约漂移） | 对应 usage `unknown` | `python -c "from integrated_app.app_server import create_app; print([r.path for r in create_app().routes])"`，比对 4.3 表 |
| 某 usage 的引擎侧能力与路由侧能力冲突且无文档裁定（如 breeze streaming） | **不**记 unknown（本契约已裁定为 `unsupported` + note） | 已裁定，无需运行时验证 |

**禁止**把以下情况写成 `unknown`：
- 引擎未加载 / 未激活（→ `engine_inactive` warning）；
- 缺 `.pt`（→ `derived_cache_missing` warning）；
- 缺 `.txt`（→ `missing_asset`）；
- 采样率规格漂移（→ `note`，以 `config.yaml` 为准）。

当前基线（`ca53396`）的期望值：`unknowns == []`（4 引擎全部可静态判定）。

---

## 9. `summary` 计算口径

- `status_counts`：对 `engines[]` 的 `status` 计数，四键必须齐全（含 0）。
- `ui_ready_engines` / `api_only_engines`：以 `ui_tabs` 是否为空切分；一个引擎只会出现在其中一边。
- `policy`：`clone_unverified_allow` 取 `get_config().pydantic_config.security.clone_unverified_allow`（`config_models.py:644`）；`current_engine` 取 `registry.current_engine`；`voxcpm2_ready` 取 `registry.is_voxcpm_ready()`。
- `excluded`：固定 4 条（见第 12 节），与音色无关，便于报告直接引用。
- `unknowns`：`engines[]` 中 `status == "unknown"` 或 language 判定退化的条目汇总；每项必须带 `verify`。

---

## 10. 与 `/api/persona/table` 的隔离（不得改动）

| 项 | `/api/persona/table`（既有，冻结不动） | `/api/persona/{name}/engine-matrix`（本轮新增） |
|---|---|---|
| 形状 | `{"status":"ok","records":[[...]],"total":n}`，**每行固定 5 列** | 见第 2 节 |
| 列语义 | `name` / `"✅ 已固化"` / `file_size` / `created_at` / `description 前 50 字` | 不适用 |
| 实现 | `routes/persona.py:257-288` → `get_persona_detail_table()`（`persona_manager.py:324-388`） | 新端点，独立组装 |
| 数据源 | `PERSONA_DIR/*.wav` 目录扫描（`persona_manager.py:348`） | `load_voice_profile(name)` 单音色 |
| 改动禁令 | **不得**新增第 6 列、不得把矩阵塞进 `records`、不得让 `total` 语义变化 | 不得复用 `records` 结构 |

唯一共享点：音色存在性口径都是 `PERSONA_DIR/{name}.wav`（`persona_manager.py:348`、`:572`），矩阵不得引入第二套「音色集合」定义。

---

## 11. 非目标与本轮明确不做

1. **v1.2 已补：IndexTTS / Breeze 克隆与导演页的音色下拉**（`indextts2_clone.html`、`indextts20_clone.html`、`breeze_clone.html`、`breeze_direction.html`）；v1.0 冻结时未做，原先的 `ui_entry = none` 已被 v1.2 覆盖。
2. 不改 `generic/clone` 的 UI 缺位（help 页已标「API 专用（无 UI）」：`templates/tabs/help.html:301`）。
3. 不新增/修改 `.pt` 生成策略、不改 `load_persona_embedding` 的 `EngineNotLoadedError` 语义。
4. 不统一 `spec.py` 与 `config.yaml` 的采样率（只记录差异）。
5. 不把矩阵接入 `persona.html` 表格页（V2）。
6. 不修 OpenAI 兼容端点「不传参考音频」的问题（只记录）。

### V2 建议（后续迭代，不进 v1.0 验收；首项已在 v1.2 落地）

- ~~给 `indextts2_clone` / `indextts20_clone` / `breeze_clone` / `breeze_direction` 增加 `persona_name` 下拉~~（v1.2 2026-12-25 已完成，复用 `/api/persona/list` 与 `persona_list` 注入白名单）。
- 在 `persona.html` 行尾增加「适配」按钮，打开矩阵抽屉。
- 为 breeze `generate_streaming` 补 HTTP 路由后再把 `streaming` 翻成 `usable`。
- 让 `openai_api._generate_voxcpm2` 真正传 `reference_audio_path`（当前把音色名当 instruction，`:1139-1149`）。

---

## 12. 范围外实体（报告必须附注，固定 4 条）

| 实体 | kind | 排除原因 | 证据（file:line） |
|---|---|---|---|
| `voicebox` | 辅助引擎 | 音频→音频音色转换，不实现 `TTSEngine`（文本→语音），无「音色 × 文本生成」适配面 | `engine_interface.py:948-962`；`routes/generate/voicebox/convert.py:6-12`、`:106-113` |
| `step-audio-editx` | 辅助引擎 | 音频编辑（参考音频 + 编辑指令 → 编辑音频），不做文本→语音 | `engine_interface.py:964-978`；`routes/generate/step_audio_editx/edit.py`（路由仅收编辑参数，无 `persona_name`） |
| `SenseVoiceSmall` | 辅助小模型 | ASR（语音识别），用于转写/参考文本，无音色生成能力 | `config.yaml:27`；`config.py:114`、`:159-160`（`VOXCPM2_ASR_PATH`） |
| `speech_zipenhancer` | 辅助小模型 | 降噪/语音增强，无音色生成能力 | `config.yaml:28`；`config.py:115`、`:164-165`（`VOXCPM2_DENOISER_PATH`） |

报告输出要求：在正文末尾以**一行一条**的形式打印 `实体 — 原因 — file:line`，不得省略证据。

---

## 13. 与三份只读调研的差异更正（实现方必读）

| # | 调研结论 | 核对结果 | 证据 |
|---|---|---|---|
| 1 | 「非法 persona id → 403」 | **不符**：`_validate_persona_id` 抛 `ValidationError(status_code=400)`，实际返回 400；`routes/persona.py:310` 的 docstring 写 403 是文档错误 | `exceptions.py:326-352`；`middleware/error_handler.py:258-264`；`routes/persona.py:310` |
| 2 | 「streaming 无 UI 入口」 | **不符**：`voice_clone` 与 `voice_design` 长文本模式携带 `persona_name` POST `/api/generate/streaming_sse` | `voice_clone.html:515`、`:528`；`voice_design.html:733`、`:745` |
| 3 | 「VoxCPM2 语言列表 = 注册实参 zh/en/ja/ko」 | **不完整**：`get_metadata()` 优先读 `config.yaml`，voxcpm2 为 30 语种；注册实参仅兜底。若照调研用 4 语种会大量误报 | `engine_interface.py:751-779`；`config.yaml:38`；`engine_interface.py:886` |
| 4 | 「sample_rate 冲突只能 unknown」 | **可裁定**：权威 = `config.yaml`（`engine_interface.py:751-779` + `tests/test_engine_sample_rate_consistency.py:6-16`），`spec.py:63-65` 的 48000 为遗留值（仅 `tests/test_spec.py` 引用），记 `note` 不影响 status | `spec.py:4-12`、`:63-65`；`config.yaml:42`、`:54`、`:69`、`:118` |
| 5 | 「breeze 流式建议 unsupported」 | **采纳**，并补一条通用规则：status 以 **HTTP 可达**为准，引擎侧存在但无路由 → `unsupported` + `note` | `engines/breeze_tts2/engine.py:698`；`routes/tabs.py:101-102` |
| 6 | 调研未提 OpenAI 兼容端点 | **补充**：`/v1/audio/speech` 会校验 persona 与授权，但生成时不传参考音频（音色名被当 instruction），故不计入 `clone` | `openai_api.py:831-859`、`:1139-1149` |
| 7 | 「persona_list 仅 5 tab 注入」 | **成立**，但仅描述注入范围，不能等同于「UI 入口范围」 | `routes/tabs.py:245-250` |

---

## 14. 决策点确认结论（2026-12-23 用户确认，已冻结）

用户已确认全部按建议冻结，以下结论对实现与测试具有同等约束力，不得再自行解释：

| # | 决策点 | **确认结论** |
|---|---|---|
| **P1** | 非法 persona id 的 HTTP 码 | **= 400**：复用 `_validate_persona_id`（`exceptions.py:326-352`）产生的 400 即为本端点的最终返回码；`routes/persona.py:310` 的「403」docstring 属文档错误，另立工单修正，不在本轮改动。**禁止**在新端点特判 403。 |
| **P2** | `ui_entry` 结构 | **按建议：usage→枚举的对象**（键 = `usages` 中的用法，值 = `select`/`datalist`/`none`；无可用用法时 `{}`）。 |
| **P3** | indextts2/20 的 clone 遇「无 `.pt` 且 VoxCPM2 未加载」 | **按建议：`status = usable` + `warning.code = derived_cache_missing`**，不改 status、不记 unknown。 |
| **P4** | breeze streaming（引擎有方法、无 HTTP 路由） | **按建议：`unsupported` + `note`** 注明引擎侧已具备该方法（`engines/breeze_tts2/engine.py:698`）。 |
| **P5** | status 判定优先级 | **按建议：`unsupported` 先于 `missing_asset` 先于 `usable`**（第 3.2 节算法即为冻结算法）。 |
| **P6** | OpenAI 兼容端点（`voice` = 音色名） | **按建议：不计入 voxcpm2 的 `clone`**，只在 `note` 记录「校验 persona/授权但未传 `reference_audio_path`」（`openai_api.py:1139-1149`）。 |

解除冻结条件：仅当用户再次显式确认；任何与上述结论冲突的实现或测试一律视为缺陷。

---

## 15. 证据索引（本文件引用的全部 file:line）

| 文件 | 关键行 | 用途 |
|---|---|---|
| `app/integrated_app/routes/persona.py` | 46 / 53 / 56-68 / 228-254 / 257-288 / 291-313 / 310 | 前缀、正则、校验、list、table、delete、403 文档偏差 |
| `app/integrated_app/exceptions.py` | 139-164 / 326-352 | 404 / 400 |
| `app/integrated_app/middleware/error_handler.py` | 105-110 / 258-264 | 错误信封、TTSError 透传 |
| `app/integrated_app/voice_profile.py` | 60-104 / 126-157 / 84 / 86 | VoiceProfile、指纹、语言/授权缺省 |
| `app/integrated_app/persona_manager.py` | 272-303 / 324-388 / 391-408 / 426-545 / 512-524 / 548-598 / 593 | 列表、5 列、consent、嵌入陷阱、profile 解析 |
| `app/integrated_app/persona_metadata.py` | 45-55 / 94 | 三态授权、语言缺省 |
| `app/integrated_app/engine_interface.py` | 43-73(探测) / 751-779 / 877-919 / 922-932 / 936-946 / 948-962 / 964-978 / 984-994 | 元数据优先级、6 引擎注册 |
| `app/integrated_app/routes/generate/engine_discovery.py` | 43-73 / 76-91 / 94-118 / 121-157 | 能力探测、可用性、capabilities、list |
| `app/integrated_app/config_models.py` | 644-651 | `clone_unverified_allow` 默认 True |
| `config.yaml` | 27 / 28 / 32-42 / 44-54 / 59-69 / 108-118 | ASR/降噪、四主引擎语言与采样率 |
| `app/integrated_app/spec.py` | 4-12 / 63-65 | 采样率遗留不一致 |
| `app/integrated_app/routes/generate/utils_render.py` | 438-483 | resolve_persona_ref（禁用） |
| `app/integrated_app/routes/generate/utils_engine.py` | 167-239 | 就绪判定（含 2.5/2.0 槽位坑） |
| `app/integrated_app/routes/generate/generic/clone.py` | 96-221 / 106 / 140-166 / 179-182 / 190-206 | 唯一 persona 克隆通用端点 |
| `app/integrated_app/routes/generate/voxcpm2/clone.py` | 112-163 / 166-176 / 254-256 / 310-320 / 363 / 394-400 / 455-470 | clone / ultimate / prompt |
| `app/integrated_app/routes/generate/voxcpm2/design.py` | 83-92 / 178-207 / 225 | design_anchor |
| `app/integrated_app/routes/generate/voxcpm2/script.py` | 98-112 / 178-214 / 188 | script |
| `app/integrated_app/routes/generate/voxcpm2/streaming.py` | 161-221 / 514-523 / 596 / 757-766 / 910-918 | streaming 三路由 |
| `app/integrated_app/script_planner.py` | 423-500 / 487-489 | speaker_map 引擎归属校验（unsupported 分支） |
| `app/integrated_app/routes/generate/indextts2/synthesize.py` | 123-135 / 180-211 / 270-274 / 290-292 | 版本闸门、参数面、无 persona |
| `app/integrated_app/engines/indextts2_engine.py` | 959-973 / 1330-1351 / 1353-1398 / 1400-1421 / 1423-1442 / 1445-1455 | 语言回退、NotImplementedError、clone |
| `app/integrated_app/routes/generate/breeze_tts2/clone.py` | 21-118 / 32 / 50-76 / 89 | breeze clone |
| `app/integrated_app/routes/generate/breeze_tts2/direction.py` | 21-134 / 33 / 52-78 / 80-81 / 102-109 | breeze ultimate |
| `app/integrated_app/routes/generate/breeze_tts2/design.py` | 20-90 / 25-36 | 无 persona |
| `app/integrated_app/routes/generate/breeze_tts2/_ref.py` | 22-79 / 47 / 69-78 | persona + ref_text 强制 |
| `app/integrated_app/engines/breeze_tts2/engine.py` | 450-455 / 567 / 603-638 / 640-667 / 698-723 | 转写硬校验 / design / clone / ultimate / streaming |
| `app/integrated_app/routes/tabs.py` | 56-78 / 101-102 / 245-250 | tab id、breeze tabs、persona_list 注入 |
| `app/integrated_app/templates/tabs/voice_clone.html` | 57-65 / 515 / 528 | select + streaming 入口 |
| `app/integrated_app/templates/tabs/ultimate_clone.html` | 57-65 | select |
| `app/integrated_app/templates/tabs/voice_design.html` | 83-94 / 733 / 745 | saved 面板 select + streaming 入口 |
| `app/integrated_app/templates/tabs/script.html` | 54-60 | datalist |
| `app/integrated_app/templates/tabs/indextts2_clone.html` | 9 / 25 | 版本声明 + select `persona_name` |
| `app/integrated_app/templates/tabs/indextts20_clone.html` | 12 / 28 | 版本声明 + select `persona_name` |
| `app/integrated_app/templates/tabs/breeze_clone.html` | 22 | select `persona_name` |
| `app/integrated_app/templates/tabs/breeze_direction.html` | 21 | select `persona_name` |
| `app/integrated_app/templates/tabs/help.html` | 301-302 | generic/clone 与 streaming_audio 标 API 专用 |
| `app/integrated_app/openai_api.py` | 831-859 / 1139-1149 | persona 校验但不消费 |
| `tests/test_engine_sample_rate_consistency.py` | 6-16 | config 为采样率权威 |

---

## 16. 变更记录

| 版本 | 日期 | 说明 |
|---|---|---|
| v1-draft | 2026-12-23 | 基于 `ca53396` + 三份只读调研起草；含 7 处证据更正（第 13 节） |
| v1.2 | 2026-12-25 | 补齐 IndexTTS 2.5/2.0 克隆页与 Breeze 克隆/导演页的已保存音色下拉；`ui_entry` 全部变为 `select`，`api_only_engines=[]`；`/api/generate/indextts2` 新增 `persona_name`（上传优先，授权/审计同口径） |
