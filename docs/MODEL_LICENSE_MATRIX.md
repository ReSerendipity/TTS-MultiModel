# TTS-MultiModel 模型许可矩阵

矩阵版本：`2026-12-05.1`（与 `app/integrated_app/licensing.py` 的 `LICENSE_MATRIX_VERSION` 一致）

本表回答两个问题：**这套权重能不能商用**、**商用前是否需要额外书面授权**。项目代码本身是 Apache-2.0；权重不随仓库分发，以下结论以各上游官方许可为准，不构成法律意见。

| 引擎 ID | 显示名 | 权重许可 | 可商用 | 需书面授权 | 依据 |
|---|---|---|---|---|---|
| `voxcpm2` | VoxCPM2 | Apache-2.0 | 是 | 否 | 上游仓库 LICENSE |
| `indextts2` | IndexTTS 2.5 | bilibili Model Use License | 否 | 是（向 bilibili 登记并取得书面授权） | `docs/model-cards/IndexTTS-2.5.yaml` |
| `indextts20` | IndexTTS 2.0 | bilibili Model Use License | 否 | 是（向 bilibili 登记并取得书面授权） | `docs/model-cards/IndexTTS-2.0.yaml` |
| `voicebox` | Voicebox VC | MIT | 是 | 否 | 上游仓库 LICENSE |
| `step-audio-editx` | Step-Audio-EditX | Apache-2.0 | 是 | 否 | 上游仓库 LICENSE |
| `edge-tts` | Edge-TTS | LGPL-3.0 客户端 + 微软在线服务条款 | 否（默认） | 否，但须自行核实服务条款 | `config.yaml` engines.edge-tts |
| `breeze-tts2` | Breeze TTS 2 | BreezeBlue Research and Non-Commercial License | 否 | 是（仅研究与非商用） | `docs/model-cards/Breeze-TTS-2.yaml` |

## 运行时行为

- 默认（`TTS_COMMERCIAL_MODE` 未设置或为 `0`）：全部引擎可见，UI 仍展示各自许可标签。
- 商用模式（`TTS_COMMERCIAL_MODE=1`）：
  - `GET /api/engines/list` 只返回 `commercial_allowed=true` 的引擎，并在 `hidden_engines` 中列出被隐藏项及原因；
  - `GET /api/engines/{id}/info` 对非商用引擎返回 `403`；
  - **所有 `/api/generate/*` 生成端点**在统一守卫 `_check_engine_ready()` 中校验实际引擎许可，非商用引擎返回 `403`（`error_type=license_blocked`），不能绕过 `/api/engines/list` 直连；
  - Edge-TTS 直连端点与主引擎失败后的 Edge-TTS 自动降级同样返回 `403`，不会把非商用在线服务当作兜底；
  - 前端 `static/js/license_guard.js` 会隐藏对应侧栏入口，避免误选。
- 导出/生成接口的响应头与结果元数据应携带 `license` 字段；若下游需要二次分发，请同时保留本矩阵版本号。

## 变更纪律

1. 新增/替换权重时，先补 `docs/model-cards/<model>.yaml` 的 `license_upstream`，再更新本表与 `licensing.py`。
2. 任何“可商用”结论必须有上游 LICENSE 原文或官方书面授权作为依据；没有依据时填“未登记/不可商用”，不得猜测。
3. 矩阵版本递增后，FAM-09 的 EULA 重新展示逻辑应把新版本视为需要重新接受。
