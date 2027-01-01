# 发布验证记录（RELEASE_VERIFICATION）

> 按 `REPOSITORY_GUIDELINES.md` §10.5 维护：发布后留可复核记录。
> 记录口径：只写可复核事实（GitHub Release API、Actions 运行 URL、资产 digest 实测）；未执行的验证项显式标为「未覆盖」，不冒充已验。

## v2.12.6（2026-11-23 发布）

| 项 | 结果 | 证据 |
|---|---|---|
| Release | published（非 draft） | https://github.com/ReSerendipity/TTS-MultiModel/releases/tag/v2.12.6 |
| tag → 提交 | `v2.12.6` → `0c02943399fe` | `git rev-parse v2.12.6^{commit}` |
| 版本位一致 | tag `v2.12.6` == `version.json` `2.12.6` == `pyproject.toml` `2.12.6` == `config.yaml` `2.12.6` | `git show v2.12.6:<file>` |
| 资产清单 | `TTSMultiModel-Setup-v2.12.6.exe`（318,880,901 B）、`TTSMultiModel-Setup-v2.12.6.exe.sha256`（98 B） | Release API（2026-12-29 回读） |
| 安装器 SHA256 | `.exe.sha256` 内容 `6d6e13d6…de95` 与 GitHub 资产 digest 逐字符一致 | `gh api` 回读资产 + 比对（2026-12-29） |
| 发布工作流 | `Desktop Installer (Windows)` success；`release-gate` success；`Docker Build & Publish` success | run [45163668603](https://github.com/ReSerendipity/TTS-MultiModel/actions/runs/45163668603)、[45163668747](https://github.com/ReSerendipity/TTS-MultiModel/actions/runs/45163668747)、[45163668758](https://github.com/ReSerendipity/TTS-MultiModel/actions/runs/45163668758) |
| 真机安装 / 自更新冒烟 | **未覆盖**（本次只做资产与清单核对，未执行 /S 安装与更新链路） | — |

## 已知口径偏差

- 本 Release（v2.12.6）资产未附 `SHA256SUMS.txt`，且 v2.11.0–v2.12.6 手工发版资产均缺 `SHA256SUMS.txt` 与签名产物（仅 `.exe` + `.exe.sha256`）。
- **2027-01-01 本地整改（未推送/未发版）**：`desktop-installer.yml` 已补生成 `SHA256SUMS.txt` 并用 `family-release` SSH Ed25519 签出 `SHA256SUMS.txt.sig`，与 exe / `.exe.sha256` / `.exe.sha256.sig` 共 5 个资产上传；`release-please.yml` 的 `build-release` 已统一产出 `SHA256SUMS.txt`（+ `.sig`）。上述修复自下一次发版生效；历史 v2.12.6 资产是否补挂、旧 draft 是否清理属 owner 裁决事项，记录在 2027-01-01 审查报告待确认清单。

## 待办

- 真机 `/S` 安装、启动、自更新链路冒烟待补，完成后在本文件追加记录。
- 历史 Release（v2.11.0–v2.12.6）资产缺口：待 owner 裁决是否补挂 `SHA256SUMS.txt` / 签名产物或仅在新版本起执行。
