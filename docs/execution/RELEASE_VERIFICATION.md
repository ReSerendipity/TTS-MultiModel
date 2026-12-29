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

- 本 Release 资产未附 `SHA256SUMS.txt`（当前为单产物 `*.exe.sha256`，与 §10.1 字面「Release 资产须附 `SHA256SUMS.txt`」存在差异）；是否按家族口径修订条款或补 `SHA256SUMS.txt`，待治理侧裁决。

## 待办

- 真机 `/S` 安装、启动、自更新链路冒烟待补，完成后在本文件追加记录。
