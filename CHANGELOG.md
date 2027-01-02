# Changelog

> 说明：以下历史条目中提及的 `AGENTS.md` 为**本地维护、不随仓库分发**的资产（`.gitignore` 已忽略）；条目仅为变更发生时的历史记录，clone 读者无需在仓库中查找该文件。同理，条目中提及的 `docs/project/`、`docs/_devarchive/`、`docs/reports/`、`docs/agents/` 等本地文档路径已于 2026-11-04 迁至 `local/docs-archive/`（本地归档，未随仓库发布），条目内路径按迁移前写法原样保留。
> 分片约定（2027-01-01）：本文件为现行片（`[Unreleased]` + `v2.8.0` 起版本）；旧版本（≤ `v2.7.0`）已移至 [`CHANGELOG-2026-part1.md`](CHANGELOG-2026-part1.md)，正文未改。

## [2.14.0](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.13.0...v2.14.0) (2027-01-02)


### Features

* **backup:** O4 覆盖边界 —— 备份集从「只有 history.db」变成整集（密钥/版本库/审计日志）并如实记账缺项 ([9fe6986](https://github.com/ReSerendipity/TTS-MultiModel/commit/9fe698683f525cb068b2e5049d65ecb2a88dba84))
* **brand:** 紫色图标补白色圆角底 ([46c6939](https://github.com/ReSerendipity/TTS-MultiModel/commit/46c6939f5ff255f6b84a86532a97ed25fde45430))
* **ci:** 新增 scripts/gpu_golden_baseline.py 固定10条文本真实合成基线（GPU补验 P1-[#5](https://github.com/ReSerendipity/TTS-MultiModel/issues/5)） ([4714769](https://github.com/ReSerendipity/TTS-MultiModel/commit/4714769801c804bedfbeb4ade8f3c42e2a2b3c08))
* **cli:** 增加 serve 兜底与系统运维视图（ADR-0005 P4） ([8a3b10c](https://github.com/ReSerendipity/TTS-MultiModel/commit/8a3b10c5dc9e2af2232c89a8f8a22e689019fc06))
* **cli:** 增加模型/引擎/下载/LoRA/训练管理（ADR-0005 P3） ([3d980b2](https://github.com/ReSerendipity/TTS-MultiModel/commit/3d980b22ff9c1311b8a42f2e8dc8fba241a58c7b))
* **cli:** 增加音色库与历史记录管理、batch 断点续跑（ADR-0005 P2） ([39feac9](https://github.com/ReSerendipity/TTS-MultiModel/commit/39feac9755b4d123d4be88a1772e9f2def636176))
* **cli:** 复用已运行的本地服务，避免每次生成重载模型 ([54dbd42](https://github.com/ReSerendipity/TTS-MultiModel/commit/54dbd42a7178fa7593c35622fe8880544adbf1b5))
* **cli:** 扩展 CLI 覆盖全部合成引擎与后处理（ADR-0005 P1） ([cd3d300](https://github.com/ReSerendipity/TTS-MultiModel/commit/cd3d3005df2baaf032629b7d6918b3a3f06d3480))
* **db:** history.db 反馈字段迁移 v008（P2-[#8](https://github.com/ReSerendipity/TTS-MultiModel/issues/8)） ([215ca3b](https://github.com/ReSerendipity/TTS-MultiModel/commit/215ca3b7fbad9cd6a3485bf3079bcade3534ea08))
* **desktop:** 原生标题栏 + 单文件安装包 ([17e8b28](https://github.com/ReSerendipity/TTS-MultiModel/commit/17e8b28745f703766e0a576df5031a447ad37e52))
* **desktop:** 瘦包 + 程序内下载管理（引导态真机口径） ([a24c44d](https://github.com/ReSerendipity/TTS-MultiModel/commit/a24c44d65fc593a6310ec15c94f32d0765f27165))
* **desktop:** 补齐自更新第 7 步——安装完自动重启应用 ([96efe69](https://github.com/ReSerendipity/TTS-MultiModel/commit/96efe69f98985344729e2d9c8216a80f6ad25103))
* **devx:** git hooks 自动 bootstrap——post-checkout 首次克隆自动设置 core.hooksPath，install.bat/sh 安装时自动启用 .githooks，README 补充说明 ([8f79842](https://github.com/ReSerendipity/TTS-MultiModel/commit/8f79842d1ab321ce8e9a0a130255d2bfec07a586))
* **downloads:** 下载页接入 Breeze 隔离环境一键安装 ([e2f724e](https://github.com/ReSerendipity/TTS-MultiModel/commit/e2f724e92ba5b6dd73bd754395cefae744e99c64))
* **downloads:** 模型下载管理器——framework-only 分发的用户侧产品化 ([8015a98](https://github.com/ReSerendipity/TTS-MultiModel/commit/8015a983bdd6a65af414bea97d86097fce300d71))
* **downloads:** 模型下载管理器（framework-only 口径的用户侧产品化） ([73d7024](https://github.com/ReSerendipity/TTS-MultiModel/commit/73d702467b395d18ac007a7656b5853f4334bf87))
* **downloads:** 模型清单（官方源）+ 修复模型下载失败误报 ([6384d48](https://github.com/ReSerendipity/TTS-MultiModel/commit/6384d481ac296b27df81d0cd7584d0f75716b821))
* **downloads:** 环境包产线（runtime-v1）+ 清单更新 ([cb6f31d](https://github.com/ReSerendipity/TTS-MultiModel/commit/cb6f31d86ebaf798ec5d0292a3a2344aeefbc73c))
* **edge-tts,watermark:** NEXT 落地 P2 —— 授权钉住/水印默认开关/Edge-TTS CPU 兜底注册 ([f9b7325](https://github.com/ReSerendipity/TTS-MultiModel/commit/f9b732549d6a4b644507a91f96055763b6c104f8))
* **engines:** 接入 Breeze TTS 2 引擎（声音设计/克隆/导演/流式/事件标记） ([bb73862](https://github.com/ReSerendipity/TTS-MultiModel/commit/bb73862665f82669be7f3b83a553b6c46f4cd44c))
* **engines:** 接入 Breeze TTS 2 引擎（声音设计/克隆/导演/流式/事件标记）+ 桌面发布包剔模（framework-only） ([4e803e3](https://github.com/ReSerendipity/TTS-MultiModel/commit/4e803e3b983f71bfedb25ad8593bf7953536db9c))
* **f6:** 未检行分类/隔离预案/回滚断言脚本与 B19/B25/B28 决策口径回写 ([e63e517](https://github.com/ReSerendipity/TTS-MultiModel/commit/e63e517d54f923db54799b83f29ec6f31a556614))
* **guardrail:** 护栏对抗语料与拦截基线、坏案例回流与 multimodel 判定入口（LLM 应用工程评估 P1-1/P1-2） ([dc37b80](https://github.com/ReSerendipity/TTS-MultiModel/commit/dc37b8040f228ec652d785d312548edae273e1bd))
* **installer:** 桌面安装包注册 tts-multimodel 全局 CLI 命令 ([0ff13c7](https://github.com/ReSerendipity/TTS-MultiModel/commit/0ff13c7fe83947f6d31daf5c8cfb249dfa63c3df))
* migrate model/runtime downloads to ModelScope public repos and bump to 2.11.0 ([0a83e85](https://github.com/ReSerendipity/TTS-MultiModel/commit/0a83e85ead2ab70d23e77524b926ad4152c1a4fe))
* **mlops:** 模型卡目录 + LoRA 训练产物 card.yaml schema（评估 P0-[#2](https://github.com/ReSerendipity/TTS-MultiModel/issues/2)/[#3](https://github.com/ReSerendipity/TTS-MultiModel/issues/3)） ([a1a863e](https://github.com/ReSerendipity/TTS-MultiModel/commit/a1a863e2c2ab60d51b321df672efa7c97fe0510e))
* **observability:** 缓存命中率与慢查询可观测基线（后端设计评估 P1-1/P1-2） ([272b8bf](https://github.com/ReSerendipity/TTS-MultiModel/commit/272b8bf648563cf6649e7143cec78bc51acbec39))
* **ops:** O4 备份链路可修半边——F3 死路径退役、覆盖可判定、调度登记产物（阶段 9） ([56ea027](https://github.com/ReSerendipity/TTS-MultiModel/commit/56ea0279296bdc43a045bbc5bc0299869ebfa2de))
* **persona:** 克隆与导演页接入已保存音色下拉 ([873ecb8](https://github.com/ReSerendipity/TTS-MultiModel/commit/873ecb87e73cbab34f044893e3f424416391674b))
* **persona:** 新增音色 × 四主引擎适配矩阵端点与表格徽章 ([12c33a1](https://github.com/ReSerendipity/TTS-MultiModel/commit/12c33a11e9ab743e7563099cf0a0595bb8c92025))
* **quality:** NEXT 落地 P0 —— 感知评分口径 / 流式真分片 / 训练台账（评估 70/100 → P0 三项） ([937cb4d](https://github.com/ReSerendipity/TTS-MultiModel/commit/937cb4df0643794cdfc07abd45917b2e69515c1a))
* **runtime:** 安装模式切「在线拉官方索引」，不再托管 GB 级环境包 ([2faeb91](https://github.com/ReSerendipity/TTS-MultiModel/commit/2faeb9100562451dfce5de128b6f52f2b3dc2d19))
* **scripts:** .qoder 本地资产层快照/回退点机制（待批 item6.3） ([aac8110](https://github.com/ReSerendipity/TTS-MultiModel/commit/aac811061db28d724843e75df62998ea35f3a4c8))
* **script:** 剧本 Schema 接入生成流程与说话人感知分块 ([7c8a239](https://github.com/ReSerendipity/TTS-MultiModel/commit/7c8a239cc92909d2343be71bb3db8dcfb4ca2313))
* **security:** 审计日志 HMAC 链防篡改与镜像先扫后推（安全合规 P1-1 / 供应链 P1-2） ([372f118](https://github.com/ReSerendipity/TTS-MultiModel/commit/372f118593f93b088f00c1d8582076c93cfc83e5))
* **text:** 分块支持 token 预算与受保护片段 ([1017752](https://github.com/ReSerendipity/TTS-MultiModel/commit/10177525d719fea1ec92265e5e8c9310d35fb00c))
* **training:** 训练检查点状态与恢复增强，模型校验流程收敛 ([9023424](https://github.com/ReSerendipity/TTS-MultiModel/commit/9023424bdf4775f8fd21879856da065f2ff2fe0d))
* **tts:** 段内增量流式与引擎注册表单事实源 ([2d8b77d](https://github.com/ReSerendipity/TTS-MultiModel/commit/2d8b77dc91949a74343f3f045ffe2089505b0926))
* **ui:** 流式边收边播与联合进度 ([f6102a2](https://github.com/ReSerendipity/TTS-MultiModel/commit/f6102a2777b043a75166910cfb829496409cef9e))
* **upstream-sync:** 落地 2.5 参数面 + prompt_text 链路与护栏 + 上游同步探针 ([#142](https://github.com/ReSerendipity/TTS-MultiModel/issues/142)) ([77e6ae6](https://github.com/ReSerendipity/TTS-MultiModel/commit/77e6ae638ee3ee69f4458cd0cb9457d989f4938b))
* **web:** 主题三态、自托管标题字体按需加载与静态资源指纹 ([d8b633f](https://github.com/ReSerendipity/TTS-MultiModel/commit/d8b633f1dd04e3f22401b6af2382aa7f521189f1))
* **web:** 弹窗可访问性、标签页缓存与前端体积预算门禁 ([83bdfb1](https://github.com/ReSerendipity/TTS-MultiModel/commit/83bdfb111843b455b6a8572b6d27760e1845aa74))
* 家族版本/许可契约、generate 工具拆分与 Voicebox VC 更新 ([5550ce1](https://github.com/ReSerendipity/TTS-MultiModel/commit/5550ce10cf2155df33abba3cecad1c66a12fa65d))


### Bug Fixes

* **breeze:** engine 层自愈长文本提前 EOS，不再静默返回废音频 ([012472d](https://github.com/ReSerendipity/TTS-MultiModel/commit/012472d6b8509fbf6f9be09eebeac2408da17ef9))
* **breeze:** Web 引擎层接入隔离 venv 委托，根治 5.x 噪音路径 ([339ee06](https://github.com/ReSerendipity/TTS-MultiModel/commit/339ee0640b4f202451a92680754abefedd7cdec2))
* **breeze:** 依赖隔离到 transformers 4.57.3 venv，根治 5.x 兼容层噪音 ([c019b30](https://github.com/ReSerendipity/TTS-MultiModel/commit/c019b302755fdda645d9140cf609ecf5f1cad4f3))
* **breeze:** 委托子进程 --no-remote 杜绝递归 + instruction 经 --control 传递 ([86d0b0f](https://github.com/ReSerendipity/TTS-MultiModel/commit/86d0b0f4806a8f725b9074adf1d31002251c7542))
* **breeze:** 拦截指令语言不匹配导致的静默废音频 ([3d62415](https://github.com/ReSerendipity/TTS-MultiModel/commit/3d6241516eb1a57797822f3a7b766aa52850b158))
* **breeze:** 补回 transformers 5.x 移除的兼容符号，恢复 Breeze TTS 2 加载与推理 ([9f382dd](https://github.com/ReSerendipity/TTS-MultiModel/commit/9f382dd0318a2e701de74b71f6f1670edf01d324))
* **build:** 打包时显式补拷完整性公钥进卷 ([f5f22d0](https://github.com/ReSerendipity/TTS-MultiModel/commit/f5f22d01b8fb5b6569322a98cae0c936d9b7f6f6))
* **build:** 瘦包 bootstrap 布局规范化与自包含自检 ([bc5a722](https://github.com/ReSerendipity/TTS-MultiModel/commit/bc5a7222853182ca691b7fd3bd3a48f413c19a73))
* **build:** 自包含自检的 PowerShell 引号剥离问题 ([d52b29a](https://github.com/ReSerendipity/TTS-MultiModel/commit/d52b29a5a69e0ee4e9a3cece025627930996c2f2))
* **bundle:** torch 残留判定只看顶层 site-packages\\torch ([ad419d9](https://github.com/ReSerendipity/TTS-MultiModel/commit/ad419d9c5194d0cc5d902f0df00548abcdb5730f))
* **ci+tests:** build-release 固定 tag 检出防错版资产 + 两处 flaky 用例根治 ([e31664a](https://github.com/ReSerendipity/TTS-MultiModel/commit/e31664a01dd103a743b6fa9693bf07db70541c18))
* **ci+tests:** build-release 固定 tag 检出防错版资产 + 两处 flaky 用例根治 ([49332cc](https://github.com/ReSerendipity/TTS-MultiModel/commit/49332ccb23431925c88499728550bd716aada68e))
* **ci:** correct attest subject-name to hyphenated lowercase image ref ([1628cff](https://github.com/ReSerendipity/TTS-MultiModel/commit/1628cffe28ef126c09fb1a289ac69f3d7fd7729c))
* **ci:** correct attest subject-name to hyphenated lowercase image ref ([d3b6465](https://github.com/ReSerendipity/TTS-MultiModel/commit/d3b6465f4f484928c991f1acce49680345da82fb))
* **ci:** DCO 按"提交作者"豁免自动化，否则自动发版路径结构上不可用 ([e2a7beb](https://github.com/ReSerendipity/TTS-MultiModel/commit/e2a7beb3ce5faf2e4e6b0497adce60c6f56b9cc2))
* **ci:** DCO 按提交作者豁免自动化 —— 否则自动发版路径结构上不可用 ([2ecd993](https://github.com/ReSerendipity/TTS-MultiModel/commit/2ecd993c0b0b3b2fe2edfb7d22493c248bf935e9))
* **ci:** derive attestation subject-name from IMAGE_NAME instead of hardcoding ([41a02bf](https://github.com/ReSerendipity/TTS-MultiModel/commit/41a02bfd46eaaab4c3ab35365dda19fbae1b0254))
* **ci:** lowercase GHCR scan ref via bash expansion instead of broken docker tag ([9dcaf8c](https://github.com/ReSerendipity/TTS-MultiModel/commit/9dcaf8cf73e075d49786413d9cf40822945c41ef))
* **ci:** lowercase GHCR scan ref via bash expansion instead of broken docker tag ([4499680](https://github.com/ReSerendipity/TTS-MultiModel/commit/4499680b9bc2060c2ba3712739054f8b0ec1e05e))
* **ci:** release-please 三处静默失效——它其实从没发过版（merge 需等 v2.2.2 tag 落地） ([3571030](https://github.com/ReSerendipity/TTS-MultiModel/commit/3571030d2d3b3cdd3173e820ad91b5b88e7a94df))
* **ci:** training-extra hub 上界随 AI 栈迁移改 &lt;2.0 ([daa60fe](https://github.com/ReSerendipity/TTS-MultiModel/commit/daa60fe7486b0cedf95f5a3edbdfe879330788d8))
* **ci:** verify-relaunch 加 checkout + gh --repo，修 release download 无 git 上下文 ([5a9b4d5](https://github.com/ReSerendipity/TTS-MultiModel/commit/5a9b4d599432f06e63c891d6a45867fcb211c693))
* **ci:** 修正镜像 attestation 的 subject-name 引用 ([f5699f8](https://github.com/ReSerendipity/TTS-MultiModel/commit/f5699f8e9df77f350ffd7a224c66709de52cfb4f))
* **ci:** 发版门禁链的 stdout 钉成 UTF-8，去掉本机必须 PYTHONUTF8=1 的隐含前提 ([7f59f17](https://github.com/ReSerendipity/TTS-MultiModel/commit/7f59f1746238e2c30dad0ce386b43974b125a421))
* **ci:** 增量包 OutDir 改绝对路径，避开 staging 内 Set-Location 导致 tar 打不开 zip ([817b112](https://github.com/ReSerendipity/TTS-MultiModel/commit/817b112c92af9d449a49fd2e5f4935a9af361e53))
* **ci:** 增量包 workflow 自建最小安装根，修 start_portable.py 缺失 ([6772438](https://github.com/ReSerendipity/TTS-MultiModel/commit/67724382c888621ed7073ab3cacdaaf988e11e99))
* **ci:** 性能门禁不再拿噪声当信号（issue [#118](https://github.com/ReSerendipity/TTS-MultiModel/issues/118)） ([ccb2fbd](https://github.com/ReSerendipity/TTS-MultiModel/commit/ccb2fbdd886a3eba1584f0d02591d8de00fb1630))
* **ci:** 性能门禁不再拿噪声当信号（issue [#118](https://github.com/ReSerendipity/TTS-MultiModel/issues/118)） ([88c68d0](https://github.com/ReSerendipity/TTS-MultiModel/commit/88c68d0be9d5398a1e35163f027c0ba58ad8f266))
* **ci:** 把 release-please 从"永远绿的空转"修成真会发版（含两个静默失效点） ([1b94d1d](https://github.com/ReSerendipity/TTS-MultiModel/commit/1b94d1dc0dfd6bdfc1c39c9a6ce2a4dbc4a6b8e1))
* **ci:** 规范引用状态消费者按字节提取标记，消除本机环境下的一条假红 ([0628969](https://github.com/ReSerendipity/TTS-MultiModel/commit/0628969956400932dc4baa84259f88cb6397105d))
* **ci:** 训练层依赖安装显式约束 huggingface-hub&lt;1.0 ([49b44e9](https://github.com/ReSerendipity/TTS-MultiModel/commit/49b44e9ece452542d679ab4f39683bae8fe55beb))
* **ci:** 验收脚本改用 appPid 避开只读变量冲突 ([73deff6](https://github.com/ReSerendipity/TTS-MultiModel/commit/73deff6cece1074db72fc71a56ec5846129952e4))
* **cli:** legacy 模型加载改为离线优先，修复 batch 默认来源不可用 ([5107c04](https://github.com/ReSerendipity/TTS-MultiModel/commit/5107c04aed445d9c09f1f39f552ba5f84dfe9d7c))
* **cli:** 接通 indextts20 引擎入口，支持 CLI 选择 IndexTTS 2.0/2.5 ([43d859a](https://github.com/ReSerendipity/TTS-MultiModel/commit/43d859a7f857d6f2026f99b98be63917d5e049db))
* **cli:** 收敛 P1/P3 适配层的 mypy 新增错误 ([4800c52](https://github.com/ReSerendipity/TTS-MultiModel/commit/4800c52819180b77b160a65c654dc2c93363023e))
* **cli:** 版本横幅从 pyproject 动态读取，消除 v2.1.0 硬编码漂移 ([8a43be7](https://github.com/ReSerendipity/TTS-MultiModel/commit/8a43be755ee675dff46bb0694d6783856532b179))
* **cli:** 让 legacy design 的 --json 返回结构化结果 ([9ffddfc](https://github.com/ReSerendipity/TTS-MultiModel/commit/9ffddfcf1dca7545b7a0d09b40ac9e88a713abff))
* **config:** vram_gb/ram_gb 放宽为 ge=0 修复 F4 校验回退（无权重引擎 0 值为真实语义） ([cabed0f](https://github.com/ReSerendipity/TTS-MultiModel/commit/cabed0fb628c1ce093c533865d5607ea59155ddb))
* **deploy:** ghcr 镜像引用同步仓库改名——TTS_MultiModel→TTS-MultiModel 后 metadata-action 推送名变为 tts-multimodel ([e4ce08e](https://github.com/ReSerendipity/TTS-MultiModel/commit/e4ce08e3bb9f3107c208a5b643e627971294b29f))
* **deploy:** k8s 清单声明 ghcr 拉取凭证要求，README 给出建法 ([eb1ea08](https://github.com/ReSerendipity/TTS-MultiModel/commit/eb1ea0867ab221c353f3d3edbef9c9551c37e420))
* **deploy:** k8s 清单的镜像名从"tts-multimodel"改成工作流真推的"tts_multimodel"，并加一条同源闸 ([6d41f96](https://github.com/ReSerendipity/TTS-MultiModel/commit/6d41f968c902c98be375f4056023c4d27c4465d4))
* **deploy:** k8s 清单里的镜像名改成工作流真正推的那个，并加一条同源闸 ([81a6ecd](https://github.com/ReSerendipity/TTS-MultiModel/commit/81a6ecdf6f754fc7e3f53c95b058c3d9321ad0f2))
* **deps:** descript-audiotools 改 --no-deps 约定安装——撤销 protobuf 降级（Trivy 实证 3.19.6 带 4 个 HIGH CVE） ([13c6cd8](https://github.com/ReSerendipity/TTS-MultiModel/commit/13c6cd822bb8edbe03adf3fb8e3b63bd4809cc00))
* **deps:** einops 提为核心依赖，并把"声明了却没钉版"这一类变成门禁（镜像探针抓出来的） ([7084a26](https://github.com/ReSerendipity/TTS-MultiModel/commit/7084a2650066f14f8085fe96ed5ce255c8edf54f))
* **deps:** G4③ 三份依赖清单的红闭环，并把闸搬进 pytest（脚本被 gitignore，CI 从没跑过） ([1a5b766](https://github.com/ReSerendipity/TTS-MultiModel/commit/1a5b76684e22d8e94a0131041bfa727fa699e82b))
* **deps:** pillow 12.3.0 → 13.0.0 整组迁移（lock + 便携钉装同批） ([a3c5fc5](https://github.com/ReSerendipity/TTS-MultiModel/commit/a3c5fc5030b681024f0dd2efe60c35c9b66c1db8))
* **deps:** 真解 descript-audiotools × tensorboardX 钻石——tensorboardX 2.6.0 + protobuf 3.19.6 ([fd317f3](https://github.com/ReSerendipity/TTS-MultiModel/commit/fd317f34fc9801a571059c97638a66b59406f164))
* **deps:** 补声明 indextts 加载链五个缺失依赖 + Pin 闸增加已接受冲突登记机制 ([c7b88d8](https://github.com/ReSerendipity/TTS-MultiModel/commit/c7b88d866cd39b1b35d7c37cea560438eb3ed80b))
* **deps:** 补声明 openai-whisper——indextts.utils.tokenizer 顶层硬导入（runtime 实装第 6 个缺口） ([0f0da89](https://github.com/ReSerendipity/TTS-MultiModel/commit/0f0da896fb62780beb494758cf346f036f072fe6))
* **deps:** 补声明 wetext/inflect/noisereduce/pynvml——VoxCPM 生成路径首跑即崩的缺失依赖 ([8e8e80e](https://github.com/ReSerendipity/TTS-MultiModel/commit/8e8e80e0f2ce0a0a70276315cfac2cc9ff97a854))
* **desktop:** 升级 zip 至 9.3.0 并关闭 updater 插件 zip feature，消除 Trivy CRITICAL CVE-2026-115905 ([2d48405](https://github.com/ReSerendipity/TTS-MultiModel/commit/2d484051cc68c43c4ca8824140171c7e125146a0))
* **desktop:** 壳更新端点与示例头部正名为现仓名 TTS-MultiModel ([82976b4](https://github.com/ReSerendipity/TTS-MultiModel/commit/82976b4bf0822edd5eac79dacae6d5bc2f88b3fc))
* **desktop:** 引导运行库优先使用 bootstrap/python 嵌套解释器 ([0c5c7f1](https://github.com/ReSerendipity/TTS-MultiModel/commit/0c5c7f115c2e8bd8d2b32f23632475127dc48b17))
* **desktop:** 按实际后端端口动态授权 IPC 并清理启动页死代码 ([60df01f](https://github.com/ReSerendipity/TTS-MultiModel/commit/60df01f67db8795c8d5733fb18cc63ccade2cbda))
* **desktop:** 统一自适应 CSRF 优雅关闭并补齐壳命令清单 ([b2baed4](https://github.com/ReSerendipity/TTS-MultiModel/commit/b2baed4f2dffc0f729f422394e184e6a3f504a1e))
* **docker:** deadsnakes 索引没抓下来时硬停，不再两步之后炸成"Unable to locate package" ([eadb585](https://github.com/ReSerendipity/TTS-MultiModel/commit/eadb5857743766e9f79447c266e3dbf59fd670d2))
* **docker:** deadsnakes 索引没抓下来时硬停（推翻 bash-builtins 假设） ([9204682](https://github.com/ReSerendipity/TTS-MultiModel/commit/9204682a27c07c233ef66b414585c86b819fb968))
* **docker:** PBS 校验按原始文件名下载——sha256sum -c 按清单文件名核对 ([a9e20d0](https://github.com/ReSerendipity/TTS-MultiModel/commit/a9e20d0c11ebb1727d65ad497d6824067d9ab3ed))
* **docker:** Python 3.12 获取链弃 deadsnakes PPA，改 PBS 钉版 + SHA256SUMS 校验 ([f252ee8](https://github.com/ReSerendipity/TTS-MultiModel/commit/f252ee89fa481010ff3ea3fbed85a871239e86c3))
* **docker:** 两阶段 ensurepip 后升级 setuptools&gt;=78.1.1，消 Trivy HIGH ([6006254](https://github.com/ReSerendipity/TTS-MultiModel/commit/600625478924ed5426e34b6931660ec9bd14fb3a))
* **docs:** F7 文档解释器入口改指仓库唯一解析入口 + F8 钩子漂移登记（阶段 13） ([20d13d6](https://github.com/ReSerendipity/TTS-MultiModel/commit/20d13d647cbd18cd086eae18102454fdc1e15af0))
* **docs:** GOTCHAS 迁到 docs/ 根，修掉 .gitignore 白名单陷阱 ([f98c83c](https://github.com/ReSerendipity/TTS-MultiModel/commit/f98c83c48fdfda5440eb208a4c66be9dcaa98f87))
* **downloads:** detect nested bootstrap runtime ([66f99ab](https://github.com/ReSerendipity/TTS-MultiModel/commit/66f99ab346fa9e2c1d103077e0e5e1ed5e8423e7))
* **engine-registry:** edge-tts 补入 EngineName 枚举（P2 后续修正） ([d4a8d05](https://github.com/ReSerendipity/TTS-MultiModel/commit/d4a8d050fb0ccc32255cf2c5e2f8ed47fd0e4c36))
* **engines:** 2.5/2.0 共用类的两处错误文案点名了错的变体 ([2ffafdf](https://github.com/ReSerendipity/TTS-MultiModel/commit/2ffafdf5f5b05c213039ad9f05f8d8636587c604))
* **engines:** backfill transformers 4.52 symbols so IndexTTS 2.5 runs on 5.20.2 ([ba78502](https://github.com/ReSerendipity/TTS-MultiModel/commit/ba7850212903887e25f4b5c6d0237707fff76e55))
* **engines:** engines/__init__ 缺参覆盖抹脏生产元数据 + IndexTTS 引导收尾 ([140b396](https://github.com/ReSerendipity/TTS-MultiModel/commit/140b396bc7dd03827d148929b76995e4be433085))
* **engines:** extend indextts_tf_compat shim for transformers 5.20.2 ([ddee738](https://github.com/ReSerendipity/TTS-MultiModel/commit/ddee738ee83eac713084015d177e4ce6d59d9cc0))
* **engines:** support 4.x check_model_inputs form for breeze vendor on 5.20.2 ([dd19417](https://github.com/ReSerendipity/TTS-MultiModel/commit/dd19417be928a22041f6afbbd890d61b967aed80))
* **engines:** 直连加载先清场再预检，修复 12GB 卡直切引擎必 503 ([#84](https://github.com/ReSerendipity/TTS-MultiModel/issues/84)) ([e348155](https://github.com/ReSerendipity/TTS-MultiModel/commit/e3481554ec4d6408a006a4f0166ed6140ccf6103))
* **engines:** 移除 engines/__init__ 缺参重复注册（生产元数据污染）+ 守卫与依赖收口 ([a82454e](https://github.com/ReSerendipity/TTS-MultiModel/commit/a82454e3110350ef356c6b52255375cf377cc4a5))
* **engines:** 预热绕开串行队列与用户请求并发 → CUDA device-side assert（已定位并修） ([afd98b1](https://github.com/ReSerendipity/TTS-MultiModel/commit/afd98b15e7ad96e72ac9cabf460827a2f96fba7e))
* **f6:** 执行 D 批隔离 15 条 needs_manual（主表 333→318，回滚实测通过） ([e126584](https://github.com/ReSerendipity/TTS-MultiModel/commit/e1265846f678ce84adb5c2d395103b0cb1aa4319))
* **generate:** 修四处生成路径缺陷并补异常场景用例，纠正 mypy 基线口径 ([fb4f3f7](https://github.com/ReSerendipity/TTS-MultiModel/commit/fb4f3f77354b2acf37f5511b5c985fb8c7f67c31))
* **generate:** 补回 utils_common 共享依赖导入，恢复拆分后的命名空间兼容 ([87fac36](https://github.com/ReSerendipity/TTS-MultiModel/commit/87fac36a5ef8069893a40dbbb5cf590416e7eee5))
* **githooks:** check-engine-specs 按引擎粒度分级 —— 部分权重开发机不再结构性假红 ([#174](https://github.com/ReSerendipity/TTS-MultiModel/issues/174)) ([cf9cd65](https://github.com/ReSerendipity/TTS-MultiModel/commit/cf9cd65fd2ddd0b20b681f5af6cc562582246f93))
* **githooks:** pre-push 门禁 fail-closed —— 编码断言 + 业务代码触碰强制 -Full ([#172](https://github.com/ReSerendipity/TTS-MultiModel/issues/172)) ([47f32d7](https://github.com/ReSerendipity/TTS-MultiModel/commit/47f32d78e37c5fd0db796011f88433307558a20b))
* **hooks:** OpenAPI 快照钩子改用可移植解释器入口 ([9ec1ad4](https://github.com/ReSerendipity/TTS-MultiModel/commit/9ec1ad4e55ed0dc32af160bb8f4cce58d736967b))
* **installer:** OutFile 版本号改用 APP_VERSION 变量 ([d183cc5](https://github.com/ReSerendipity/TTS-MultiModel/commit/d183cc519d5bfff53393bf8d18f9f44ba98bb86f))
* **integrity:** unify model checksum manifest path and generator ([ac120c3](https://github.com/ReSerendipity/TTS-MultiModel/commit/ac120c38f44aae7e11a65fd15fca241a0a7aaba0))
* **lint:** mypy 棘轮随 vendor 接入归零新增（override 豁免 + shim setattr 注入） ([c82f995](https://github.com/ReSerendipity/TTS-MultiModel/commit/c82f995411b9ed7d121f81381be6c3b8661f0625))
* **metadata:** 项目 URLs 指向现仓名与 main 分支 ([4504a5f](https://github.com/ReSerendipity/TTS-MultiModel/commit/4504a5fb6bfc6d9539f1189d33148929f7cb6b46))
* **monitor:** get_metrics 快照字典显式标注 dict[str, Any]——修复 [#171](https://github.com/ReSerendipity/TTS-MultiModel/issues/171) 引入的 3 个 mypy 新错（snap 被推断为 dict[str, object]） ([bf66a68](https://github.com/ReSerendipity/TTS-MultiModel/commit/bf66a68b78e31a1377c6de900c748913101ca96c))
* **monitor:** HealthMonitor 共享状态加锁 + 并发守护用例（含一次"测试没有鉴别力"的实测纠正） ([#171](https://github.com/ReSerendipity/TTS-MultiModel/issues/171)) ([e3d0ffb](https://github.com/ReSerendipity/TTS-MultiModel/commit/e3d0ffbefb7cbc95f8728346139b44dd4552a6ea))
* **openai:** tts-1-hd 从必然 500 改成 400 + 出路；smoke 补 2.5 真合成与状态谓词修正 ([02023ba](https://github.com/ReSerendipity/TTS-MultiModel/commit/02023ba33fd61ca11edbc6840c28182fc41e6949))
* **ops:** O4 备份调度注册成文 + O3 切换演练扩多路径 + F8 钩子接线（2026-11-06 整改轮） ([28d41ff](https://github.com/ReSerendipity/TTS-MultiModel/commit/28d41ffc383c54c6b9323346416e5a8d2f8ed021))
* **persona:** 音色 bundle 导出改走目录白名单查表，消除 py/path-injection 告警 ([#277](https://github.com/ReSerendipity/TTS-MultiModel/issues/277)) ([d10922f](https://github.com/ReSerendipity/TTS-MultiModel/commit/d10922f2aa7120cdd0fd322d9891bcbe2c78a638))
* **release:** config.yaml 从 RP 的 extra-files 摘掉，并给每条自动位加"真能命中"的闸 ([e760590](https://github.com/ReSerendipity/TTS-MultiModel/commit/e760590bc4ee6bbc9a6002c81c2fd2e045bb7c63))
* **release:** config.yaml 从 RP 的 extra-files 摘掉，并给每条自动位加"真能命中"的闸 ([b973070](https://github.com/ReSerendipity/TTS-MultiModel/commit/b973070d54ab0228b8ab9e1ea0e4da7de9a78676))
* **routes:** 通用引擎就绪检查 + 移除上传件本地预览（CodeQL sink 清零） ([995d419](https://github.com/ReSerendipity/TTS-MultiModel/commit/995d419d5985b13c88a2df5e359025d8454d925c))
* **scripts:** pin-cross 门禁不再被一次丢包打死（顺序抓 97 个包 → 并发 + 重试） ([0155ce8](https://github.com/ReSerendipity/TTS-MultiModel/commit/0155ce895cd4571a87db27a969a4e75e420dc0f9))
* **scripts:** 修复 download_models.py 里遗留的 stash 冲突标记 ([2eda5a7](https://github.com/ReSerendipity/TTS-MultiModel/commit/2eda5a7785a95b41b3866e0140a18f3e7cd083e7))
* **security:** CSRF 密钥不可用时拒绝启动（清单已重生成并重签，可正常合并） ([47bceac](https://github.com/ReSerendipity/TTS-MultiModel/commit/47bceac58e5f1e7b6a439a020136731096477551))
* **security:** CSRF 密钥拿不出来时拒绝启动，不再 warning 后无签名继续跑 ([f229ac3](https://github.com/ReSerendipity/TTS-MultiModel/commit/f229ac3dd0f394c0931d685e7e486f2b2c4536b7))
* **security:** CSRF 密钥按 0600 落盘，CodeQL [#1](https://github.com/ReSerendipity/TTS-MultiModel/issues/1) 走"真加固 + 有据抑制"而不是空消音 ([7d76e1c](https://github.com/ReSerendipity/TTS-MultiModel/commit/7d76e1c48835afe3ad7fb807b127d83d8249c790))
* **security:** LoRA 卡片与历史操作按钮改事件闭包接线，消除 onclick 属性注入 ([#99](https://github.com/ReSerendipity/TTS-MultiModel/issues/99)) ([5a8750a](https://github.com/ReSerendipity/TTS-MultiModel/commit/5a8750a9f7ff4f2aadd7a955554893a6c523d765))
* **security:** setuptools A21 分诊登记 + D3 计数连动，补全豁免三处同步 ([ed6c3dc](https://github.com/ReSerendipity/TTS-MultiModel/commit/ed6c3dc0e83a0080854e6c7ac6698307e67461e5))
* **security:** Trivy setuptools 70.3.0 归因误报按 §10.4 登记豁免（带证据链与到期） ([5dd2308](https://github.com/ReSerendipity/TTS-MultiModel/commit/5dd2308811287396c2a9a904744b4809178f48cf))
* **security:** updateLoraInfo 信息面板同源裸插值收口（[#99](https://github.com/ReSerendipity/TTS-MultiModel/issues/99) UI 验证中发现） ([5349fe1](https://github.com/ReSerendipity/TTS-MultiModel/commit/5349fe1137c0cc430ed5ad67e9048fe025ef3677))
* **security:** wheel 漏打完整性清单三件套，且 enforce 开着没清单时静默跳过自检 ([a6fb119](https://github.com/ReSerendipity/TTS-MultiModel/commit/a6fb119be6e1a3a743056c025af03caa239eb738))
* **security:** wheel 补齐完整性清单三件套；enforce 开着却没清单改为拒绝启动 ([295710b](https://github.com/ReSerendipity/TTS-MultiModel/commit/295710b829928b9954b10b9833f5e6f2097b58f8))
* **security:** 收口 P0 认证/依赖/内容安全/设置白名单缺口 ([fbfae5c](https://github.com/ReSerendipity/TTS-MultiModel/commit/fbfae5c0f691222cb7d9e1ad0fac954091831a22))
* **security:** 收口 P1 路径/并发/限流/Tauri 加固缺口 ([0cde837](https://github.com/ReSerendipity/TTS-MultiModel/commit/0cde837d2d562fa3925a6207f3e263b6e4dd9ca1))
* **security:** 显式声明审计字典类型，消掉棘轮多出的那 1 条 mypy 错误 ([236b7c9](https://github.com/ReSerendipity/TTS-MultiModel/commit/236b7c94c51c49f8996faaf82dcde379e55cbd4e))
* **security:** 消解 CodeQL 三处新增 HIGH 告警（DOM-XSS 模式与路径包含） ([158f228](https://github.com/ReSerendipity/TTS-MultiModel/commit/158f2286f31fbac92f563621fc99d6d0229b4b3d))
* **security:** 路径包含性与对外错误面各收敛到一处 ([#155](https://github.com/ReSerendipity/TTS-MultiModel/issues/155)) ([a0fefb3](https://github.com/ReSerendipity/TTS-MultiModel/commit/a0fefb3859235ba18237c21a0e3a259492060d6b))
* **security:** 转义 step-audio-editx / voicebox 成功页的请求可控插值 ([#153](https://github.com/ReSerendipity/TTS-MultiModel/issues/153)) ([d525b01](https://github.com/ReSerendipity/TTS-MultiModel/commit/d525b011c248b832c5108a2c68feda8514f8ec2d))
* **server:** type ssl_kwargs as dict[str, Any] for uvicorn kwargs unpack ([9f994dd](https://github.com/ReSerendipity/TTS-MultiModel/commit/9f994dd5ebb7114f9f2b988b355aa94731355a67))
* **sre:** D-2 降级链修复（自动降级+edge-tts 直连路由+守卫放宽）+ D-1/AGENTS 决策登记（阶段4） ([036e78b](https://github.com/ReSerendipity/TTS-MultiModel/commit/036e78b6e092da36e88b056055172f5ee22ca05e))
* **sre:** 回滚脚本兼容 merge 提交 + Bus Factor 登记 + 回滚版本位硬停断言（阶段3） ([019436a](https://github.com/ReSerendipity/TTS-MultiModel/commit/019436a15e6d8b09edd2d30c4964f2e7417cd31d))
* **streaming:** 空参考音频路径按未提供处理 ([db43beb](https://github.com/ReSerendipity/TTS-MultiModel/commit/db43beb1bae9a7a36fad7b4a3fac557fb4b1cfde))
* sync official URLs and re-sign integrity manifest for TTS-Turbo ([0021291](https://github.com/ReSerendipity/TTS-MultiModel/commit/0021291719a9d8a4397697e9e069754c13cb5cae))
* **training:** lora_card artifacts 路径校验改双风格（POSIX+Windows） ([17f1f3e](https://github.com/ReSerendipity/TTS-MultiModel/commit/17f1f3eb9c3bd2be27dcae3dec59cfb89c721439))
* **types:** 修复 14 个 mypy 类型错误并收紧棘轮基线 89→87 ([e973133](https://github.com/ReSerendipity/TTS-MultiModel/commit/e973133ba51805ac0c38409f9c7f439fdb2df402))
* **ui:** [#130](https://github.com/ReSerendipity/TTS-MultiModel/issues/130) —— 16 处（不是 7 处）内联事件属性不再把服务器值拼进 JS 字符串，加一条全仓闸 ([c7cf76d](https://github.com/ReSerendipity/TTS-MultiModel/commit/c7cf76d53f92fc626931af16daa1a3de8c26b995))
* **ui:** 16 处内联事件属性不再把服务器值拼进 JS 字符串，改成 data-* + 事件委托（[#130](https://github.com/ReSerendipity/TTS-MultiModel/issues/130)） ([45bd176](https://github.com/ReSerendipity/TTS-MultiModel/commit/45bd176fb0f89c2d7cebbf900ccae68c4b199549))
* **ui:** theme_lang.js 缓存击穿（URL 加独立版本参数） ([259c9ae](https://github.com/ReSerendipity/TTS-MultiModel/commit/259c9aef2569963d7a7466af59619ba51f3a5b4c))
* **ui:** TTSApp.lang 补挂 openMenu——语言下拉按钮点击无响应 ([1f9f34a](https://github.com/ReSerendipity/TTS-MultiModel/commit/1f9f34aefe964b8988f821f2a415c75993c0ce7e))
* **ui:** 下载管理页不再被首页标签内容覆盖 ([36eabf1](https://github.com/ReSerendipity/TTS-MultiModel/commit/36eabf11b73581f12797e919229c36d1393abe28))
* **ui:** 切页脏表单守卫改走页内 ConfirmDialog——window.confirm 渲染在宿主层 ([8bec22e](https://github.com/ReSerendipity/TTS-MultiModel/commit/8bec22e3ee62c2b5909f52b3256a7c8bf39b68a0))
* **ui:** 历史表原地刷新后全空——renderRows 把记录 id 当文件名传 inferEngine ([5b7ac26](https://github.com/ReSerendipity/TTS-MultiModel/commit/5b7ac2672e99c5f63e454d89282b06eae7aaa4fa))
* **ui:** 固定标准端口 7869 + Breeze 引擎标签 + 生成区引擎状态条 ([b3b68c6](https://github.com/ReSerendipity/TTS-MultiModel/commit/b3b68c66d08a8a1a4737855166b9068fa6953858))
* **ui:** 引导卡片双向夹紧到视口 + 关于页版本改动态（tabs 上下文补 app_version） ([5134727](https://github.com/ReSerendipity/TTS-MultiModel/commit/5134727371d7e9801394fea3886bcc5c027a0f42))
* **ui:** 语言切换下拉直选 + 下载徽章三态 + 表单草稿持久化 ([5d1b657](https://github.com/ReSerendipity/TTS-MultiModel/commit/5d1b657db19ee5b10da302e2265a732217ec3dc6))
* **ui:** 隐藏面板里的授权勾选框摘除 required——persona 路径从 UI 整条发不出请求 ([583e285](https://github.com/ReSerendipity/TTS-MultiModel/commit/583e285e6a58ddda98abd4da68e032ed40362e16))
* **vendor:** 兼容新 torch 缺失 jit.script 的回退路径 ([9266199](https://github.com/ReSerendipity/TTS-MultiModel/commit/9266199dc79ce151be910b54b483d873e6d5ace4))
* **voicebox:** 修正 openvoice 导入路径与 SE 提取，恢复音色转换 ([732ac86](https://github.com/ReSerendipity/TTS-MultiModel/commit/732ac86b198311a29e5e1a55cf7d876c076db487))
* **voice:** 指纹改用 sha256 修复 bandit B324 ([8e569cd](https://github.com/ReSerendipity/TTS-MultiModel/commit/8e569cdf208d44b53d0bdd9afe6ae87ed9ec8d2c))
* **web:** 作用域化表单监听、safeStorage、事件驱动轮询与错误片段净化 ([133858f](https://github.com/ReSerendipity/TTS-MultiModel/commit/133858fee8b56548e260a95cdb80b575447ab2b3))
* **web:** 补齐主题三态多语言词条并豁免 tab_cache 高亮调用 ([2743e35](https://github.com/ReSerendipity/TTS-MultiModel/commit/2743e351cd73bbb93e8fa9b5df78c26ccf3e2b45))
* **web:** 许可横幅显示时收缩 app-shell，修复侧边栏页脚被顶出视口 ([fa607ef](https://github.com/ReSerendipity/TTS-MultiModel/commit/fa607efacfefddcc044c3ba55f6d8837bcd1977b))
* **web:** 静态资源指纹 SHA1 显式声明非安全用途 ([7e31a0a](https://github.com/ReSerendipity/TTS-MultiModel/commit/7e31a0ab671136d9589fc6d9a63956577b2268ff))
* 仓库/产品名由 TTS-Turbo 回退为 TTS-MultiModel ([8c8ef85](https://github.com/ReSerendipity/TTS-MultiModel/commit/8c8ef85385e9d86052b4272fcbd6259fbf22bdf1))
* 引擎直切 503（[#84](https://github.com/ReSerendipity/TTS-MultiModel/issues/84)）与 onclick 属性 XSS（[#99](https://github.com/ReSerendipity/TTS-MultiModel/issues/99)） ([9a6181a](https://github.com/ReSerendipity/TTS-MultiModel/commit/9a6181af8471c24ecfe927c665554f832f94402e))
* 收口 P2 水印/性能/类型/一致性技术债 ([db2cda7](https://github.com/ReSerendipity/TTS-MultiModel/commit/db2cda73678940c48d14fe58ee7863c531442071))
* 收敛 mypy 棘轮新增错误至基线以内 ([364ef92](https://github.com/ReSerendipity/TTS-MultiModel/commit/364ef92d9d04767f795c38cef2ca484adad6a384))
* 补回 t452 切片与 utils_common 被 lint 误删的依赖导入 ([a1ff5d0](https://github.com/ReSerendipity/TTS-MultiModel/commit/a1ff5d0502fe1623a668171f9dd8449c0fe4317d))
* 补回拆分后的跨模块导入并豁免 t452 切片的类型检查 ([0d4cce9](https://github.com/ReSerendipity/TTS-MultiModel/commit/0d4cce9df9c6ef8a6b9b7b9ca1426e7dba6ffd16))
* 语言下拉菜单在部分 WebView2 环境不显示 ([c0df619](https://github.com/ReSerendipity/TTS-MultiModel/commit/c0df6194bdde61cbe882c537ee30a8a11d3380da))


### Documentation

* archive dated drill and remediation records into _archive ([8999597](https://github.com/ReSerendipity/TTS-MultiModel/commit/8999597ff2f10cd7b1cb65d8dfab96c44718a4cb))
* **changelog:** 补 [Unreleased] 收录发版后未推送条目 ([d45a4d1](https://github.com/ReSerendipity/TTS-MultiModel/commit/d45a4d112701f19e9bf8eb0684ed7971b59fe0bf))
* **cli:** 补全 CLI 使用文档并统一入口名 + §8 旧位规则清理 ([#193](https://github.com/ReSerendipity/TTS-MultiModel/issues/193)) ([fdb5c11](https://github.com/ReSerendipity/TTS-MultiModel/commit/fdb5c11468ca5d81070b53e7f0b13ea74178e449))
* **dod:** 验收勾选项改绑仓内可判定依据，不再要求读者打开不入库的文件 ([324294a](https://github.com/ReSerendipity/TTS-MultiModel/commit/324294a121dcc4d3d94242da2525f65db9af59fa))
* **engines:** Breeze TTS 2 文档与 i18n 补全 + 引擎导入深度修复 ([5ee32c4](https://github.com/ReSerendipity/TTS-MultiModel/commit/5ee32c47c29df8271fbfa165bbfd215bbe36f164))
* **governance:** 完成 A4 治理整改 ([abb9d69](https://github.com/ReSerendipity/TTS-MultiModel/commit/abb9d6932039fdd59d4cb4753911578c127969c4))
* **ledger:** 公开台账脱敏本机路径并补迁移记录；dependabot 补冷却期 ([6ecb58e](https://github.com/ReSerendipity/TTS-MultiModel/commit/6ecb58e7ac613125be77c17b27ece773cb45e88c))
* **ledger:** 公开台账脱敏本机路径并补迁移记录；dependabot 补冷却期 ([92bcf55](https://github.com/ReSerendipity/TTS-MultiModel/commit/92bcf557bbaeb4e78e34b3d3023878d5122111e1))
* **ledger:** 补记 lock/venv 漂移判据与 PPA 脆弱性（[#210](https://github.com/ReSerendipity/TTS-MultiModel/issues/210) [#211](https://github.com/ReSerendipity/TTS-MultiModel/issues/211)） ([92c61ea](https://github.com/ReSerendipity/TTS-MultiModel/commit/92c61ea89e29ed92c31129c68252bb192aa84a1b))
* **ledger:** 补记 Trivy setuptools 归因误报取证链（[#212](https://github.com/ReSerendipity/TTS-MultiModel/issues/212)） ([490e561](https://github.com/ReSerendipity/TTS-MultiModel/commit/490e561b24ee37149e6a9d2f25e3e713e27312db))
* **ledger:** 补记安装器只在本地构建（[#204](https://github.com/ReSerendipity/TTS-MultiModel/issues/204)） ([db0e84f](https://github.com/ReSerendipity/TTS-MultiModel/commit/db0e84f4153d3a3960c627ae2c2e4b16a394eabc))
* **ledger:** 补记端点旧名重定向兜底与 worktree 残留（[#208](https://github.com/ReSerendipity/TTS-MultiModel/issues/208) [#209](https://github.com/ReSerendipity/TTS-MultiModel/issues/209)） ([37cae1d](https://github.com/ReSerendipity/TTS-MultiModel/commit/37cae1d4b5c839da295e6d7371d6567879b1a1c8))
* **ledger:** 记录盘符可移植闸的标定结果（通用模式未上线） ([bf8e4c5](https://github.com/ReSerendipity/TTS-MultiModel/commit/bf8e4c5276f5aa2c4a7994007e6adf869f60ee02))
* **readme:** add real web UI screenshots ([0814a47](https://github.com/ReSerendipity/TTS-MultiModel/commit/0814a47d0ba37c0ff131e5752b5816891ddaa27a))
* **readme:** add real web UI screenshots ([0c3e66f](https://github.com/ReSerendipity/TTS-MultiModel/commit/0c3e66fad355560dc4f1fd2f7c3e7506dc73f773))
* **readme:** bilingual showcase with real screenshots ([20d737f](https://github.com/ReSerendipity/TTS-MultiModel/commit/20d737fa7fe9b07a4bbf2b4b7105eaa8aa93359f))
* **readme:** bilingual showcase with real screenshots ([a299c72](https://github.com/ReSerendipity/TTS-MultiModel/commit/a299c72abb77e9fbe878699c0c9bac5e76c3ddf0))
* **readme:** Docker 示例 tag 同步 2.6.0，注明以 config.yaml version 为准 ([a7f1097](https://github.com/ReSerendipity/TTS-MultiModel/commit/a7f10970d6d5b5b45c55dc760cc978a34aa50803))
* **readme:** fix contributing link ([c017b6c](https://github.com/ReSerendipity/TTS-MultiModel/commit/c017b6c19381ee1284f7f3bdc265d6b82ede5c39))
* **readme:** README 对外/对内双版本更新（§8） ([a91b1a5](https://github.com/ReSerendipity/TTS-MultiModel/commit/a91b1a5e524f527e50ab675d40c9603b251a17cb))
* **readme:** remove demo-only screenshots and Pages demo link ([175c9fb](https://github.com/ReSerendipity/TTS-MultiModel/commit/175c9fb2e3e093e863fd7cd5f6b2f3b39374a502))
* **readme:** remove demo-only screenshots and Pages demo link ([769d2c9](https://github.com/ReSerendipity/TTS-MultiModel/commit/769d2c964ef8c1b59b5b018acaae4ec8b8590384))
* **readme:** retake screenshots after onboarding ([#221](https://github.com/ReSerendipity/TTS-MultiModel/issues/221)) ([b1f1993](https://github.com/ReSerendipity/TTS-MultiModel/commit/b1f1993b18d0b0cdf03cc176d3740ae24b173a99))
* **readme:** serve images via jsDelivr CDN ([d2a64c6](https://github.com/ReSerendipity/TTS-MultiModel/commit/d2a64c6c338ac2897e7cd3f24b010b419256a66f))
* **readme:** serve images via jsDelivr CDN ([cef8d85](https://github.com/ReSerendipity/TTS-MultiModel/commit/cef8d85c5e25ddbe9dbfd9d7b64e3c4b2712538a))
* **readme:** version showcase image filenames to bypass stale CDN cache ([#222](https://github.com/ReSerendipity/TTS-MultiModel/issues/222)) ([0e93045](https://github.com/ReSerendipity/TTS-MultiModel/commit/0e93045b463815547b315f930a31f39f32ac4a95))
* **readme:** version showcase image filenames to bypass stale CDN cache ([#222](https://github.com/ReSerendipity/TTS-MultiModel/issues/222)) ([1710e14](https://github.com/ReSerendipity/TTS-MultiModel/commit/1710e148cc5c3dc721a85ecfb7ef49bd72d15208))
* **readme:** 增加治理规范引用 ([aa94e11](https://github.com/ReSerendipity/TTS-MultiModel/commit/aa94e11513b3f756c40578d276963945e3dd0b60))
* **readme:** 架构 SVG 补 Breeze TTS 2 引擎并换带日期新名（§8.1.2/§8.1.4） ([d4d71aa](https://github.com/ReSerendipity/TTS-MultiModel/commit/d4d71aad9d1880973dd64262040cc78f5c43f0c6))
* **readme:** 英文商用 FAQ 补 Breeze TTS 2 非商用许可提示（与中文版对齐） ([404621c](https://github.com/ReSerendipity/TTS-MultiModel/commit/404621c6503568775ea07d419e15385c95ed530a))
* **readme:** 补充使用边界与合成内容标识说明 ([8be341b](https://github.com/ReSerendipity/TTS-MultiModel/commit/8be341b752126aec7e86d2e8f35fb9b59b7ad85b))
* **readme:** 补充桌面单文件安装包入口 ([bcba335](https://github.com/ReSerendipity/TTS-MultiModel/commit/bcba33502c25b4607567e208c81dc48c6b58dab5))
* **readme:** 首次引导图改为走完四步后的工作台实况（§8.1.4） ([19ca8bb](https://github.com/ReSerendipity/TTS-MultiModel/commit/19ca8bbebcafa9c41a634aed7b40ba24d3ae436a))
* **security:** §7b 复算结果落成账（复算不等于能覆盖真锁）+ 排障产物 ignore ([1500105](https://github.com/ReSerendipity/TTS-MultiModel/commit/15001058c28a6e873f63d5a7471865941c453a1c))
* **security:** post-migration exemption review — retire 18 of 20 pip-audit ignores ([8a0851d](https://github.com/ReSerendipity/TTS-MultiModel/commit/8a0851da8efc1abfd36e6303867951635da61ef8))
* **security:** post-migration exemption review — retire 18 of 20 pip-audit ignores ([c71c6f5](https://github.com/ReSerendipity/TTS-MultiModel/commit/c71c6f5fef20aea1dbba6618ca117852ebf49309))
* **security:** 把 §7b 的复算结果落成账（①②③ 已跑完，只差 ④ 真装） ([bd66d54](https://github.com/ReSerendipity/TTS-MultiModel/commit/bd66d54eb2aee4fd18f821cdfb96f27424136528))
* **security:** 登记 dependabot 4 漏洞处置（A17/A18，均需人工决策） ([7b516d3](https://github.com/ReSerendipity/TTS-MultiModel/commit/7b516d39cba4d840268fdbdc3eaf780c0e9ed19b))
* **security:** 补私密报告直达链接并按实际发布线校正支持版本 ([dd7d139](https://github.com/ReSerendipity/TTS-MultiModel/commit/dd7d139cd58e8b2af639154b4fe980c0fa17b256))
* sync repo and ghcr image URLs after rename to TTS-Turbo ([b283fc4](https://github.com/ReSerendipity/TTS-MultiModel/commit/b283fc4ba783f76124d6f40f52b695e27da54af8))
* **template:** sync screenshot provenance section from org PR template ([#231](https://github.com/ReSerendipity/TTS-MultiModel/issues/231)) ([285f891](https://github.com/ReSerendipity/TTS-MultiModel/commit/285f89178e93a2bc095f98a1026af75eb77004a8))
* **todo:** 归档 10 个已闭环段至 _archive（§18.4 A 轨） ([5f8ee67](https://github.com/ReSerendipity/TTS-MultiModel/commit/5f8ee674bf47251f2c22ca6b24da43801077a995))
* 修订 README 并补充内部文档（README.internal.md） ([#176](https://github.com/ReSerendipity/TTS-MultiModel/issues/176)) ([dacd859](https://github.com/ReSerendipity/TTS-MultiModel/commit/dacd859e725c8925c56b14d62d017acf682b3156))
* 将 TTS-06 架构与运维边界文档纳入版本控制 ([1df303b](https://github.com/ReSerendipity/TTS-MultiModel/commit/1df303b07c66e3ac2edf92f773eb559b9f3daf2e))
* 整理文档并建立 docs/INDEX.md（WO-DOC-B01） ([b09f15c](https://github.com/ReSerendipity/TTS-MultiModel/commit/b09f15c882e9da20b94ac87ba14dc18f8a80aa50))
* 新增 ARCHITECTURE.md（§12.5 通用工程件） ([4097440](https://github.com/ReSerendipity/TTS-MultiModel/commit/4097440bc01e8df5b0f29c903684303747e80250))
* 迁移 183 篇本地文档至 local、ADR 入库与 SKILL 收敛 ([34ef17f](https://github.com/ReSerendipity/TTS-MultiModel/commit/34ef17fa8bbd649c1b437a3adeaa01982c9a31e2))

## [2.13.0](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.12.6...v2.13.0) (2027-01-01)


### Features

* **persona:** 克隆与导演页接入已保存音色下拉 ([3a7e657](https://github.com/ReSerendipity/TTS-MultiModel/commit/3a7e657158783ee7dd500ace2463b5badfa9ec5c))
* **persona:** 新增音色 × 四主引擎适配矩阵端点与表格徽章 ([bc3ce98](https://github.com/ReSerendipity/TTS-MultiModel/commit/bc3ce980337c867eed9f8443374f9a62f2fbd79a))
* **training:** 训练检查点状态与恢复增强，模型校验流程收敛 ([cc6ccda](https://github.com/ReSerendipity/TTS-MultiModel/commit/cc6ccda73db3ab3f04726ee2fa7671bf2605c306))
* **web:** 主题三态、自托管标题字体按需加载与静态资源指纹 ([7160c73](https://github.com/ReSerendipity/TTS-MultiModel/commit/7160c730e53c88845401f3dff914efbd7943426e))
* **web:** 弹窗可访问性、标签页缓存与前端体积预算门禁 ([db90d46](https://github.com/ReSerendipity/TTS-MultiModel/commit/db90d461e3911ff5d37a5a92f80c3a309b858743))
* 家族版本/许可契约、generate 工具拆分与 Voicebox VC 更新 ([8ef8d55](https://github.com/ReSerendipity/TTS-MultiModel/commit/8ef8d5513679cc6ff938da0a240d5e93c06bb0a8))


### Bug Fixes

* **ci:** derive attestation subject-name from IMAGE_NAME instead of hardcoding ([e040211](https://github.com/ReSerendipity/TTS-MultiModel/commit/e0402118e85a820116ed97e49d8080d507317b28))
* **ci:** verify-relaunch 加 checkout + gh --repo，修 release download 无 git 上下文 ([62e7b0e](https://github.com/ReSerendipity/TTS-MultiModel/commit/62e7b0edb53ff0060acf33b0c3b76652dfbd3987))
* **ci:** 修正镜像 attestation 的 subject-name 引用 ([2211c7f](https://github.com/ReSerendipity/TTS-MultiModel/commit/2211c7f9c51292311459be9c911106fb06109fe0))
* **ci:** 验收脚本改用 appPid 避开只读变量冲突 ([35ced03](https://github.com/ReSerendipity/TTS-MultiModel/commit/35ced03a9646e61e88f267ad23556a9ffe897a8c))
* **cli:** 让 legacy design 的 --json 返回结构化结果 ([3a8d959](https://github.com/ReSerendipity/TTS-MultiModel/commit/3a8d95981b2849eeda9fdb41c7c9e5a200460f84))
* **desktop:** 按实际后端端口动态授权 IPC 并清理启动页死代码 ([9f4dc4f](https://github.com/ReSerendipity/TTS-MultiModel/commit/9f4dc4f2a9763b8c4f5edaa7a0182e2fcc0679b1))
* **generate:** 补回 utils_common 共享依赖导入，恢复拆分后的命名空间兼容 ([3a783e5](https://github.com/ReSerendipity/TTS-MultiModel/commit/3a783e596dfb9533f4845d67f58bb3cf890ae155))
* **integrity:** unify model checksum manifest path and generator ([7ae9e58](https://github.com/ReSerendipity/TTS-MultiModel/commit/7ae9e580990876cb303132ff42d47eef6275b5d9))
* **metadata:** 项目 URLs 指向现仓名与 main 分支 ([dcb0dd6](https://github.com/ReSerendipity/TTS-MultiModel/commit/dcb0dd61099b1efd286aaeb4e118a541da7bb196))
* **persona:** 音色 bundle 导出改走目录白名单查表，消除 py/path-injection 告警 ([#277](https://github.com/ReSerendipity/TTS-MultiModel/issues/277)) ([a718704](https://github.com/ReSerendipity/TTS-MultiModel/commit/a718704768ff1163b97c407789c5528a8617c0ed))
* **security:** 收口 P0 认证/依赖/内容安全/设置白名单缺口 ([e097092](https://github.com/ReSerendipity/TTS-MultiModel/commit/e097092671405a96ec9efe52f365bc09498472d1))
* **security:** 收口 P1 路径/并发/限流/Tauri 加固缺口 ([2f75254](https://github.com/ReSerendipity/TTS-MultiModel/commit/2f752543d8af1d68e36b69508bc606c9a817df19))
* sync official URLs and re-sign integrity manifest for TTS-Turbo ([fece2b6](https://github.com/ReSerendipity/TTS-MultiModel/commit/fece2b6b078094628824c704d430d94730197039))
* **vendor:** 兼容新 torch 缺失 jit.script 的回退路径 ([107690a](https://github.com/ReSerendipity/TTS-MultiModel/commit/107690a8f8a25cd98461825facf6e4115b56866a))
* **web:** 作用域化表单监听、safeStorage、事件驱动轮询与错误片段净化 ([2b773e4](https://github.com/ReSerendipity/TTS-MultiModel/commit/2b773e434ca9099a26e675f44fd7501a686aad79))
* **web:** 补齐主题三态多语言词条并豁免 tab_cache 高亮调用 ([461755b](https://github.com/ReSerendipity/TTS-MultiModel/commit/461755b6fc23bc538a96f35d447725248ab548b2))
* **web:** 许可横幅显示时收缩 app-shell，修复侧边栏页脚被顶出视口 ([cfa1a6b](https://github.com/ReSerendipity/TTS-MultiModel/commit/cfa1a6ba95f493e2430f91bf3c5e34c21a982dc6))
* **web:** 静态资源指纹 SHA1 显式声明非安全用途 ([3d96e07](https://github.com/ReSerendipity/TTS-MultiModel/commit/3d96e071bf1ce2e2e23cdc8b06bdeb3853e6a20b))
* 仓库/产品名由 TTS-Turbo 回退为 TTS-MultiModel ([fb40aab](https://github.com/ReSerendipity/TTS-MultiModel/commit/fb40aab263d193364c98909823858288f91bc800))
* 收口 P2 水印/性能/类型/一致性技术债 ([b50b253](https://github.com/ReSerendipity/TTS-MultiModel/commit/b50b2531474977de870b391d04b1eaa8027dad69))
* 收敛 mypy 棘轮新增错误至基线以内 ([24334fa](https://github.com/ReSerendipity/TTS-MultiModel/commit/24334fa9b767c9e277d374a1ad4e775c1f0649fb))
* 补回 t452 切片与 utils_common 被 lint 误删的依赖导入 ([b6b295c](https://github.com/ReSerendipity/TTS-MultiModel/commit/b6b295c1de71f07be2b013bd5603004d5165a558))
* 补回拆分后的跨模块导入并豁免 t452 切片的类型检查 ([54fdbde](https://github.com/ReSerendipity/TTS-MultiModel/commit/54fdbdea777de2436912c3e59b6324f40988b991))


### Documentation

* **governance:** 完成 A4 治理整改 ([eabb203](https://github.com/ReSerendipity/TTS-MultiModel/commit/eabb20339de6f07de40a2a2d877106ec6c45b0cd))
* **ledger:** 记录盘符可移植闸的标定结果（通用模式未上线） ([5e98b88](https://github.com/ReSerendipity/TTS-MultiModel/commit/5e98b881ea79117a61a7762c3c3cd55adea4eee1))
* **security:** 补私密报告直达链接并按实际发布线校正支持版本 ([41146c7](https://github.com/ReSerendipity/TTS-MultiModel/commit/41146c7a5d7478b5ca6f2de14c38a6bdcc20281a))
* sync repo and ghcr image URLs after rename to TTS-Turbo ([c93786e](https://github.com/ReSerendipity/TTS-MultiModel/commit/c93786e6e324ece78dbb0fc06aa53773a6421ccd))
* 将 TTS-06 架构与运维边界文档纳入版本控制 ([61677c5](https://github.com/ReSerendipity/TTS-MultiModel/commit/61677c5e5cf696bef03f9e3f77ffaeb539b24b93))

## [Unreleased]

### Added / Changed / Fixed
<!-- 发版前在此累积本轮变更；无内容时保留空段 -->

## [2.12.6](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.12.5...v2.12.6) (2026-11-23)


### Features

* **desktop:** 补齐桌面自更新第七步——安装完自动重启应用。更新器传 `/S /RELAUNCH` 静默安装并有序退出（`std::process::exit(0)`），NSIS 安装段用 `$CMDLINE` + `StrStr` 检测标志后 `Exec` 拉起主程序，实现「点一下 → 退出 → 自动安装 → 自动回来」的完整闭环；不再依赖 KillRunning 强杀。新增 3 项契约测试钉住 Rust/NSIS/前端三处成对存在 ([0a67627](https://github.com/ReSerendipity/TTS-MultiModel/commit/0a67627))


## [2.12.5](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.12.4...v2.12.5) (2026-11-22)


### Bug Fixes

* **ui:** 语言下拉菜单点击无响应根治——TTSApp.lang 桥接补挂 openMenu；部分 WebView2 环境下 JS 注入样式表不参与级联，菜单落到文档末尾不可见，改为关键样式内联 + 挂载自测缩放偏移 + 视口下方放不下自动向上弹；静态资源缓存版本位独立化 ([9974305](https://github.com/ReSerendipity/TTS-MultiModel/commit/9974305))
* **types:** 修复 14 个 mypy 类型错误（engine 委托返回三元组注解 / load_fn Callable 注解 / Response.body 经 bytes() 解码 / finally 释放信号量判空），棘轮基线收紧 89→87 ([0bf07b1](https://github.com/ReSerendipity/TTS-MultiModel/commit/0bf07b1))
* **i18n:** zh-tw/en/ja/ko 词表补齐引擎条与徽章三态键（engine_load_switch / engine_mismatch_prefix / engine_needed / badge_env_only / badge_ready），五词表键集一致


## [2.12.0](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.11.2...v2.12.0) (2026-11-21)


### Features

* **backup:** O4 覆盖边界 —— 备份集从「只有 history.db」变成整集（密钥/版本库/审计日志）并如实记账缺项 ([9fe6986](https://github.com/ReSerendipity/TTS-MultiModel/commit/9fe698683f525cb068b2e5049d65ecb2a88dba84))
* **brand:** 紫色图标补白色圆角底 ([46c6939](https://github.com/ReSerendipity/TTS-MultiModel/commit/46c6939f5ff255f6b84a86532a97ed25fde45430))
* **ci:** 新增 scripts/gpu_golden_baseline.py 固定10条文本真实合成基线（GPU补验 P1-[#5](https://github.com/ReSerendipity/TTS-MultiModel/issues/5)） ([4714769](https://github.com/ReSerendipity/TTS-MultiModel/commit/4714769801c804bedfbeb4ade8f3c42e2a2b3c08))
* **ci:** 锁集交叉约束检查，抓 issue [#97](https://github.com/ReSerendipity/TTS-MultiModel/issues/97) 那类上界/通配冲突 ([3cd7fb8](https://github.com/ReSerendipity/TTS-MultiModel/commit/3cd7fb81e5b0bcf1eba89226c1491a17007f3924))
* **ci:** 锁集交叉约束检查（抓 [#97](https://github.com/ReSerendipity/TTS-MultiModel/issues/97) 那类上界/通配冲突） ([db2cfdf](https://github.com/ReSerendipity/TTS-MultiModel/commit/db2cfdfd81f7ea222d9c1f3b8545d778eb8d7c89))
* **db:** history.db 反馈字段迁移 v008（P2-[#8](https://github.com/ReSerendipity/TTS-MultiModel/issues/8)） ([215ca3b](https://github.com/ReSerendipity/TTS-MultiModel/commit/215ca3b7fbad9cd6a3485bf3079bcade3534ea08))
* **desktop:** 原生标题栏 + 单文件安装包 ([17e8b28](https://github.com/ReSerendipity/TTS-MultiModel/commit/17e8b28745f703766e0a576df5031a447ad37e52))
* **desktop:** 瘦包 + 程序内下载管理（引导态真机口径） ([a24c44d](https://github.com/ReSerendipity/TTS-MultiModel/commit/a24c44d65fc593a6310ec15c94f32d0765f27165))
* **desktop:** 移植 Tauri v2 桌面壳并适配 TTS 语义（报告 P1-2） ([fcfc615](https://github.com/ReSerendipity/TTS-MultiModel/commit/fcfc615769d09ed56d1c1ce8cbc0cf67e36aa739))
* **devx:** git hooks 自动 bootstrap——post-checkout 首次克隆自动设置 core.hooksPath，install.bat/sh 安装时自动启用 .githooks，README 补充说明 ([8f79842](https://github.com/ReSerendipity/TTS-MultiModel/commit/8f79842d1ab321ce8e9a0a130255d2bfec07a586))
* **dist:** 便携分卷打包/NSIS 安装器/增量更新装配链（对应《桌面分发与安全加固-20260910》P1-3） ([c148702](https://github.com/ReSerendipity/TTS-MultiModel/commit/c148702384d807e330dfc3edba5aff7673e39e43))
* **dist:** 发布门禁五步 + 完整性诊断脚本（对应《桌面分发与安全加固-20260910》P2-1） ([76a0c34](https://github.com/ReSerendipity/TTS-MultiModel/commit/76a0c3495489d6c2a42bf5a609ae83585dea4503))
* **dist:** 发布门禁真实模式（真实资产五步门禁，P2-1 扩展） ([ffee6a6](https://github.com/ReSerendipity/TTS-MultiModel/commit/ffee6a6a69cd205b397f712c155dc86e0abb89b8))
* **dist:** 统一模型下载器 + 下载/许可文档 ([#56](https://github.com/ReSerendipity/TTS-MultiModel/issues/56)) ([e1e7ffd](https://github.com/ReSerendipity/TTS-MultiModel/commit/e1e7ffd4fa97dda9ec7768b2eeb7348990703a92))
* **dist:** 解包器检测 model 缺失时提示官方源下载路径（模型可选分发） ([ddb80ed](https://github.com/ReSerendipity/TTS-MultiModel/commit/ddb80ed940c3ccccedb0a6c2aa11d89a7a23123f))
* **downloads:** 模型下载管理器——framework-only 分发的用户侧产品化 ([8015a98](https://github.com/ReSerendipity/TTS-MultiModel/commit/8015a983bdd6a65af414bea97d86097fce300d71))
* **downloads:** 模型下载管理器（framework-only 口径的用户侧产品化） ([73d7024](https://github.com/ReSerendipity/TTS-MultiModel/commit/73d702467b395d18ac007a7656b5853f4334bf87))
* **downloads:** 模型清单（官方源）+ 修复模型下载失败误报 ([6384d48](https://github.com/ReSerendipity/TTS-MultiModel/commit/6384d481ac296b27df81d0cd7584d0f75716b821))
* **downloads:** 环境包产线（runtime-v1）+ 清单更新 ([cb6f31d](https://github.com/ReSerendipity/TTS-MultiModel/commit/cb6f31d86ebaf798ec5d0292a3a2344aeefbc73c))
* **edge-tts,watermark:** NEXT 落地 P2 —— 授权钉住/水印默认开关/Edge-TTS CPU 兜底注册 ([f9b7325](https://github.com/ReSerendipity/TTS-MultiModel/commit/f9b732549d6a4b644507a91f96055763b6c104f8))
* **engines:** 接入 Breeze TTS 2 引擎（声音设计/克隆/导演/流式/事件标记） ([bb73862](https://github.com/ReSerendipity/TTS-MultiModel/commit/bb73862665f82669be7f3b83a553b6c46f4cd44c))
* **engines:** 接入 Breeze TTS 2 引擎（声音设计/克隆/导演/流式/事件标记）+ 桌面发布包剔模（framework-only） ([4e803e3](https://github.com/ReSerendipity/TTS-MultiModel/commit/4e803e3b983f71bfedb25ad8593bf7953536db9c))
* **engines:** 新增只读引擎发现/能力查询端点（/api/engines） ([#55](https://github.com/ReSerendipity/TTS-MultiModel/issues/55)) ([9f27848](https://github.com/ReSerendipity/TTS-MultiModel/commit/9f27848fc8a3f586a9a1cf6223abe4f5cda14b61))
* **f6:** 未检行分类/隔离预案/回滚断言脚本与 B19/B25/B28 决策口径回写 ([e63e517](https://github.com/ReSerendipity/TTS-MultiModel/commit/e63e517d54f923db54799b83f29ec6f31a556614))
* **guardrail:** 护栏对抗语料与拦截基线、坏案例回流与 multimodel 判定入口（LLM 应用工程评估 P1-1/P1-2） ([dc37b80](https://github.com/ReSerendipity/TTS-MultiModel/commit/dc37b8040f228ec652d785d312548edae273e1bd))
* migrate model/runtime downloads to ModelScope public repos and bump to 2.11.0 ([0a83e85](https://github.com/ReSerendipity/TTS-MultiModel/commit/0a83e85ead2ab70d23e77524b926ad4152c1a4fe))
* **mlops:** 模型卡目录 + LoRA 训练产物 card.yaml schema（评估 P0-[#2](https://github.com/ReSerendipity/TTS-MultiModel/issues/2)/[#3](https://github.com/ReSerendipity/TTS-MultiModel/issues/3)） ([a1a863e](https://github.com/ReSerendipity/TTS-MultiModel/commit/a1a863e2c2ab60d51b321df672efa7c97fe0510e))
* **observability:** 缓存命中率与慢查询可观测基线（后端设计评估 P1-1/P1-2） ([272b8bf](https://github.com/ReSerendipity/TTS-MultiModel/commit/272b8bf648563cf6649e7143cec78bc51acbec39))
* **ops:** O4 备份链路可修半边——F3 死路径退役、覆盖可判定、调度登记产物（阶段 9） ([56ea027](https://github.com/ReSerendipity/TTS-MultiModel/commit/56ea0279296bdc43a045bbc5bc0299869ebfa2de))
* P0 Voicebox VC 真实接入 — 基于 OpenVoice ToneColorConverter 实现零样本音色转换 ([0757176](https://github.com/ReSerendipity/TTS-MultiModel/commit/0757176e27d8832cb79b97dc54bd0a879fc0ea30))
* P1 Step-Audio-EditX 音频编辑引擎接入 ([e11203f](https://github.com/ReSerendipity/TTS-MultiModel/commit/e11203f18305faffab9901965d6cb16d8f22991d))
* P2 学习报告成果落地 — dia剧本配音schema + LoRA训练编排器 + 模型格式评估 ([a7c416f](https://github.com/ReSerendipity/TTS-MultiModel/commit/a7c416f49064bb0dd930a5bae5a04c6cd7ae7ed8))
* **quality:** NEXT 落地 P0 —— 感知评分口径 / 流式真分片 / 训练台账（评估 70/100 → P0 三项） ([937cb4d](https://github.com/ReSerendipity/TTS-MultiModel/commit/937cb4df0643794cdfc07abd45917b2e69515c1a))
* **runtime:** 安装模式切「在线拉官方索引」，不再托管 GB 级环境包 ([2faeb91](https://github.com/ReSerendipity/TTS-MultiModel/commit/2faeb9100562451dfce5de128b6f52f2b3dc2d19))
* **scripts:** .qoder 本地资产层快照/回退点机制（待批 item6.3） ([aac8110](https://github.com/ReSerendipity/TTS-MultiModel/commit/aac811061db28d724843e75df62998ea35f3a4c8))
* **script:** 剧本 Schema 接入生成流程与说话人感知分块 ([7c8a239](https://github.com/ReSerendipity/TTS-MultiModel/commit/7c8a239cc92909d2343be71bb3db8dcfb4ca2313))
* **security:** integrity manifest signing (Ed25519+HMAC) with enforce, 3-tier watermark failure strategy, portable pinning ([cb5d5bf](https://github.com/ReSerendipity/TTS-MultiModel/commit/cb5d5bfb84afa4907f3d97d55778da1781496162))
* **security:** 审计日志 HMAC 链防篡改与镜像先扫后推（安全合规 P1-1 / 供应链 P1-2） ([372f118](https://github.com/ReSerendipity/TTS-MultiModel/commit/372f118593f93b088f00c1d8582076c93cfc83e5))
* **text:** 分块支持 token 预算与受保护片段 ([1017752](https://github.com/ReSerendipity/TTS-MultiModel/commit/10177525d719fea1ec92265e5e8c9310d35fb00c))
* **tts:** 段内增量流式与引擎注册表单事实源 ([2d8b77d](https://github.com/ReSerendipity/TTS-MultiModel/commit/2d8b77dc91949a74343f3f045ffe2089505b0926))
* **ui:** 模型切换器/语音创建表单/健康监控与样式增强；后端路由支撑 ([#62](https://github.com/ReSerendipity/TTS-MultiModel/issues/62)) ([7326b94](https://github.com/ReSerendipity/TTS-MultiModel/commit/7326b94b550efe82760986afd9284918f4b95181))
* **ui:** 流式边收边播与联合进度 ([f6102a2](https://github.com/ReSerendipity/TTS-MultiModel/commit/f6102a2777b043a75166910cfb829496409cef9e))
* **upstream-sync:** 落地 2.5 参数面 + prompt_text 链路与护栏 + 上游同步探针 ([#142](https://github.com/ReSerendipity/TTS-MultiModel/issues/142)) ([77e6ae6](https://github.com/ReSerendipity/TTS-MultiModel/commit/77e6ae638ee3ee69f4458cd0cb9457d989f4938b))


### Bug Fixes

* **build:** 打包时显式补拷完整性公钥进卷 ([f5f22d0](https://github.com/ReSerendipity/TTS-MultiModel/commit/f5f22d01b8fb5b6569322a98cae0c936d9b7f6f6))
* **bundle:** torch 残留判定只看顶层 site-packages\\torch ([ad419d9](https://github.com/ReSerendipity/TTS-MultiModel/commit/ad419d9c5194d0cc5d902f0df00548abcdb5730f))
* **ci+tests:** build-release 固定 tag 检出防错版资产 + 两处 flaky 用例根治 ([e31664a](https://github.com/ReSerendipity/TTS-MultiModel/commit/e31664a01dd103a743b6fa9693bf07db70541c18))
* **ci+tests:** build-release 固定 tag 检出防错版资产 + 两处 flaky 用例根治 ([49332cc](https://github.com/ReSerendipity/TTS-MultiModel/commit/49332ccb23431925c88499728550bd716aada68e))
* **ci:** correct attest subject-name to hyphenated lowercase image ref ([1628cff](https://github.com/ReSerendipity/TTS-MultiModel/commit/1628cffe28ef126c09fb1a289ac69f3d7fd7729c))
* **ci:** correct attest subject-name to hyphenated lowercase image ref ([d3b6465](https://github.com/ReSerendipity/TTS-MultiModel/commit/d3b6465f4f484928c991f1acce49680345da82fb))
* **ci:** DCO 按"提交作者"豁免自动化，否则自动发版路径结构上不可用 ([e2a7beb](https://github.com/ReSerendipity/TTS-MultiModel/commit/e2a7beb3ce5faf2e4e6b0497adce60c6f56b9cc2))
* **ci:** DCO 按提交作者豁免自动化 —— 否则自动发版路径结构上不可用 ([2ecd993](https://github.com/ReSerendipity/TTS-MultiModel/commit/2ecd993c0b0b3b2fe2edfb7d22493c248bf935e9))
* **ci:** lowercase GHCR scan ref via bash expansion instead of broken docker tag ([9dcaf8c](https://github.com/ReSerendipity/TTS-MultiModel/commit/9dcaf8cf73e075d49786413d9cf40822945c41ef))
* **ci:** lowercase GHCR scan ref via bash expansion instead of broken docker tag ([4499680](https://github.com/ReSerendipity/TTS-MultiModel/commit/4499680b9bc2060c2ba3712739054f8b0ec1e05e))
* **ci:** release-please 三处静默失效——它其实从没发过版（merge 需等 v2.2.2 tag 落地） ([3571030](https://github.com/ReSerendipity/TTS-MultiModel/commit/3571030d2d3b3cdd3173e820ad91b5b88e7a94df))
* **ci:** training-extra hub 上界随 AI 栈迁移改 &lt;2.0 ([daa60fe](https://github.com/ReSerendipity/TTS-MultiModel/commit/daa60fe7486b0cedf95f5a3edbdfe879330788d8))
* **ci:** 修复被前置门禁遮蔽的下游红灯（引擎规格门禁 / compose schema / 完整性清单） ([3d35308](https://github.com/ReSerendipity/TTS-MultiModel/commit/3d35308c7c919257fdcae93e8b7894ff0e028a92))
* **ci:** 修复配置门禁红灯与 Docker 构建 ensurepip 缺失 ([e90acba](https://github.com/ReSerendipity/TTS-MultiModel/commit/e90acba3a092c210ea66b2abc87b7be21ade1d9f))
* **ci:** 发版门禁链的 stdout 钉成 UTF-8，去掉本机必须 PYTHONUTF8=1 的隐含前提 ([7f59f17](https://github.com/ReSerendipity/TTS-MultiModel/commit/7f59f1746238e2c30dad0ce386b43974b125a421))
* **ci:** 性能门禁不再拿噪声当信号（issue [#118](https://github.com/ReSerendipity/TTS-MultiModel/issues/118)） ([ccb2fbd](https://github.com/ReSerendipity/TTS-MultiModel/commit/ccb2fbdd886a3eba1584f0d02591d8de00fb1630))
* **ci:** 性能门禁不再拿噪声当信号（issue [#118](https://github.com/ReSerendipity/TTS-MultiModel/issues/118)） ([88c68d0](https://github.com/ReSerendipity/TTS-MultiModel/commit/88c68d0be9d5398a1e35163f027c0ba58ad8f266))
* **ci:** 把 release-please 从"永远绿的空转"修成真会发版（含两个静默失效点） ([1b94d1d](https://github.com/ReSerendipity/TTS-MultiModel/commit/1b94d1dc0dfd6bdfc1c39c9a6ce2a4dbc4a6b8e1))
* **ci:** 补装训练层依赖，修复覆盖率预算门禁在 CI 结构性假红 ([d4eb222](https://github.com/ReSerendipity/TTS-MultiModel/commit/d4eb222ff987aa8e621643e777c3083ced1c393f))
* **ci:** 规范引用状态消费者按字节提取标记，消除本机环境下的一条假红 ([0628969](https://github.com/ReSerendipity/TTS-MultiModel/commit/0628969956400932dc4baa84259f88cb6397105d))
* **ci:** 训练层依赖安装显式约束 huggingface-hub&lt;1.0 ([49b44e9](https://github.com/ReSerendipity/TTS-MultiModel/commit/49b44e9ece452542d679ab4f39683bae8fe55beb))
* **cli:** 版本横幅从 pyproject 动态读取，消除 v2.1.0 硬编码漂移 ([8a43be7](https://github.com/ReSerendipity/TTS-MultiModel/commit/8a43be755ee675dff46bb0694d6783856532b179))
* **config:** vram_gb/ram_gb 放宽为 ge=0 修复 F4 校验回退（无权重引擎 0 值为真实语义） ([cabed0f](https://github.com/ReSerendipity/TTS-MultiModel/commit/cabed0fb628c1ce093c533865d5607ea59155ddb))
* **config:** 路由层改用类型化 AppConfig 访问，修复 mypy 棘轮回归 ([9f48982](https://github.com/ReSerendipity/TTS-MultiModel/commit/9f4898272c80fc97d8b7afd8482cef5312f4758a))
* **consent:** 克隆授权门禁 P0-1 + 完整性清单同步 + 移除 CONTRIBUTING.md（compliance 批次） ([#68](https://github.com/ReSerendipity/TTS-MultiModel/issues/68)) ([58d93be](https://github.com/ReSerendipity/TTS-MultiModel/commit/58d93befb4b5c72242f4f7f1aab85f83dd002efd))
* **deploy:** ghcr 镜像引用同步仓库改名——TTS_MultiModel→TTS-MultiModel 后 metadata-action 推送名变为 tts-multimodel ([e4ce08e](https://github.com/ReSerendipity/TTS-MultiModel/commit/e4ce08e3bb9f3107c208a5b643e627971294b29f))
* **deploy:** k8s 清单声明 ghcr 拉取凭证要求，README 给出建法 ([eb1ea08](https://github.com/ReSerendipity/TTS-MultiModel/commit/eb1ea0867ab221c353f3d3edbef9c9551c37e420))
* **deploy:** k8s 清单的镜像名从"tts-multimodel"改成工作流真推的"tts_multimodel"，并加一条同源闸 ([6d41f96](https://github.com/ReSerendipity/TTS-MultiModel/commit/6d41f968c902c98be375f4056023c4d27c4465d4))
* **deploy:** k8s 清单里的镜像名改成工作流真正推的那个，并加一条同源闸 ([81a6ecd](https://github.com/ReSerendipity/TTS-MultiModel/commit/81a6ecdf6f754fc7e3f53c95b058c3d9321ad0f2))
* **deps:** descript-audiotools 改 --no-deps 约定安装——撤销 protobuf 降级（Trivy 实证 3.19.6 带 4 个 HIGH CVE） ([13c6cd8](https://github.com/ReSerendipity/TTS-MultiModel/commit/13c6cd822bb8edbe03adf3fb8e3b63bd4809cc00))
* **deps:** einops 提为核心依赖，并把"声明了却没钉版"这一类变成门禁（镜像探针抓出来的） ([7084a26](https://github.com/ReSerendipity/TTS-MultiModel/commit/7084a2650066f14f8085fe96ed5ce255c8edf54f))
* **deps:** G4③ 三份依赖清单的红闭环，并把闸搬进 pytest（脚本被 gitignore，CI 从没跑过） ([1a5b766](https://github.com/ReSerendipity/TTS-MultiModel/commit/1a5b76684e22d8e94a0131041bfa727fa699e82b))
* **deps:** pillow 12.3.0 → 13.0.0 整组迁移（lock + 便携钉装同批） ([a3c5fc5](https://github.com/ReSerendipity/TTS-MultiModel/commit/a3c5fc5030b681024f0dd2efe60c35c9b66c1db8))
* **deps:** repair pydantic-core lock pair and stop Dependabot breaking it ([#92](https://github.com/ReSerendipity/TTS-MultiModel/issues/92)) ([6233ea5](https://github.com/ReSerendipity/TTS-MultiModel/commit/6233ea5861bb2beb95e286feecac6b68e0cbf446))
* **deps:** 下界回到 transformers&gt;=4.52.1,&lt;4.53，两道安全门禁改为逐条带理由的豁免 ([3e9f087](https://github.com/ReSerendipity/TTS-MultiModel/commit/3e9f087945da0ae6bd4e0aec2548a51b8ca4fef5))
* **deps:** 依赖下界回到实测能跑的 transformers 4.52.x，安全门禁改为逐条带理由的豁免 ([34e1091](https://github.com/ReSerendipity/TTS-MultiModel/commit/34e109176965270a5e495bf1e7c87fff2598440b))
* **deps:** 把"下界 vs 引擎可用性"的互斥交回决策，本 PR 只保留无争议部分 ([4b9d127](https://github.com/ReSerendipity/TTS-MultiModel/commit/4b9d127e940bf45789c6fa32adf9b8aeb00ce54a))
* **deps:** 真解 descript-audiotools × tensorboardX 钻石——tensorboardX 2.6.0 + protobuf 3.19.6 ([fd317f3](https://github.com/ReSerendipity/TTS-MultiModel/commit/fd317f34fc9801a571059c97638a66b59406f164))
* **deps:** 补声明 indextts 加载链五个缺失依赖 + Pin 闸增加已接受冲突登记机制 ([c7b88d8](https://github.com/ReSerendipity/TTS-MultiModel/commit/c7b88d866cd39b1b35d7c37cea560438eb3ed80b))
* **deps:** 补声明 openai-whisper——indextts.utils.tokenizer 顶层硬导入（runtime 实装第 6 个缺口） ([0f0da89](https://github.com/ReSerendipity/TTS-MultiModel/commit/0f0da896fb62780beb494758cf346f036f072fe6))
* **deps:** 补声明 wetext/inflect/noisereduce/pynvml——VoxCPM 生成路径首跑即崩的缺失依赖 ([8e8e80e](https://github.com/ReSerendipity/TTS-MultiModel/commit/8e8e80e0f2ce0a0a70276315cfac2cc9ff97a854))
* **deps:** 锁集三处非法约束改为合法，并把 crossconflict 检查接进 CI ([5d72213](https://github.com/ReSerendipity/TTS-MultiModel/commit/5d722130b0be0b6b5e77bae5619afe995fb6d6f6))
* **deps:** 锁集三处非法约束改到合法且与已验证环境一致，并把 crossconflict 检查接进 CI ([3edbf62](https://github.com/ReSerendipity/TTS-MultiModel/commit/3edbf62b7c214278914c2de20a31e642f89f2811))
* **desktop:** 升级 zip 至 9.3.0 并关闭 updater 插件 zip feature，消除 Trivy CRITICAL CVE-2026-115905 ([2d48405](https://github.com/ReSerendipity/TTS-MultiModel/commit/2d484051cc68c43c4ca8824140171c7e125146a0))
* **desktop:** 壳更新端点与示例头部正名为现仓名 TTS-MultiModel ([82976b4](https://github.com/ReSerendipity/TTS-MultiModel/commit/82976b4bf0822edd5eac79dacae6d5bc2f88b3fc))
* **desktop:** 引导运行库优先使用 bootstrap/python 嵌套解释器 ([0c5c7f1](https://github.com/ReSerendipity/TTS-MultiModel/commit/0c5c7f115c2e8bd8d2b32f23632475127dc48b17))
* **desktop:** 统一自适应 CSRF 优雅关闭并补齐壳命令清单 ([b2baed4](https://github.com/ReSerendipity/TTS-MultiModel/commit/b2baed4f2dffc0f729f422394e184e6a3f504a1e))
* **dist:** 发布门禁补 ⑤ 冒烟启动与磁盘释放，闭环完整性 enforce ([7b4b899](https://github.com/ReSerendipity/TTS-MultiModel/commit/7b4b899b240b153546b00940e49e7ce95b4a8267))
* **docker:** deadsnakes 索引没抓下来时硬停，不再两步之后炸成"Unable to locate package" ([eadb585](https://github.com/ReSerendipity/TTS-MultiModel/commit/eadb5857743766e9f79447c266e3dbf59fd670d2))
* **docker:** deadsnakes 索引没抓下来时硬停（推翻 bash-builtins 假设） ([9204682](https://github.com/ReSerendipity/TTS-MultiModel/commit/9204682a27c07c233ef66b414585c86b819fb968))
* **docker:** PBS 校验按原始文件名下载——sha256sum -c 按清单文件名核对 ([a9e20d0](https://github.com/ReSerendipity/TTS-MultiModel/commit/a9e20d0c11ebb1727d65ad497d6824067d9ab3ed))
* **docker:** Python 3.12 获取链弃 deadsnakes PPA，改 PBS 钉版 + SHA256SUMS 校验 ([f252ee8](https://github.com/ReSerendipity/TTS-MultiModel/commit/f252ee89fa481010ff3ea3fbed85a871239e86c3))
* **docker:** 两阶段 ensurepip 后升级 setuptools&gt;=78.1.1，消 Trivy HIGH ([6006254](https://github.com/ReSerendipity/TTS-MultiModel/commit/600625478924ed5426e34b6931660ec9bd14fb3a))
* **docker:** 修正容器内包导入路径与 ttsuser 的 home，容器才起得来 ([83eb48a](https://github.com/ReSerendipity/TTS-MultiModel/commit/83eb48a0409be1abe1de6b0883ca3ccc60333ced))
* **docker:** 容器内 import 路径与 ttsuser home 修正（liveness 长期红的下一层） ([28d9a2a](https://github.com/ReSerendipity/TTS-MultiModel/commit/28d9a2aebdd586d255f732f20f505672e54ef91f))
* **docker:** 消除 pids_limit 与 deploy.resources.limits.pids 取值冲突（Docker Smoke 长期红） ([8ab5dda](https://github.com/ReSerendipity/TTS-MultiModel/commit/8ab5dda4f786751e9e7d00123a211965cf9bbb2b))
* **docker:** 消除 pids_limit 与 deploy.resources.limits.pids 的取值冲突 ([8b39e7a](https://github.com/ReSerendipity/TTS-MultiModel/commit/8b39e7a68c97edc70a6a606484356af706431437))
* **docs:** F7 文档解释器入口改指仓库唯一解析入口 + F8 钩子漂移登记（阶段 13） ([20d13d6](https://github.com/ReSerendipity/TTS-MultiModel/commit/20d13d647cbd18cd086eae18102454fdc1e15af0))
* **downloads:** detect nested bootstrap runtime ([66f99ab](https://github.com/ReSerendipity/TTS-MultiModel/commit/66f99ab346fa9e2c1d103077e0e5e1ed5e8423e7))
* **engine-registry:** edge-tts 补入 EngineName 枚举（P2 后续修正） ([d4a8d05](https://github.com/ReSerendipity/TTS-MultiModel/commit/d4a8d050fb0ccc32255cf2c5e2f8ed47fd0e4c36))
* **engines:** 2.5/2.0 共用类的两处错误文案点名了错的变体 ([2ffafdf](https://github.com/ReSerendipity/TTS-MultiModel/commit/2ffafdf5f5b05c213039ad9f05f8d8636587c604))
* **engines:** backfill transformers 4.52 symbols so IndexTTS 2.5 runs on 5.20.2 ([ba78502](https://github.com/ReSerendipity/TTS-MultiModel/commit/ba7850212903887e25f4b5c6d0237707fff76e55))
* **engines:** EngineName 补齐 voicebox/step-audio-editx 并同步能力契约基线，重签完整性清单 ([4860d39](https://github.com/ReSerendipity/TTS-MultiModel/commit/4860d3976e85a92f2b02ad36d66d3067c8e590f3))
* **engines:** engines/__init__ 缺参覆盖抹脏生产元数据 + IndexTTS 引导收尾 ([140b396](https://github.com/ReSerendipity/TTS-MultiModel/commit/140b396bc7dd03827d148929b76995e4be433085))
* **engines:** extend indextts_tf_compat shim for transformers 5.20.2 ([ddee738](https://github.com/ReSerendipity/TTS-MultiModel/commit/ddee738ee83eac713084015d177e4ce6d59d9cc0))
* **engines:** support 4.x check_model_inputs form for breeze vendor on 5.20.2 ([dd19417](https://github.com/ReSerendipity/TTS-MultiModel/commit/dd19417be928a22041f6afbbd890d61b967aed80))
* **engines:** 直连加载先清场再预检，修复 12GB 卡直切引擎必 503 ([#84](https://github.com/ReSerendipity/TTS-MultiModel/issues/84)) ([e348155](https://github.com/ReSerendipity/TTS-MultiModel/commit/e3481554ec4d6408a006a4f0166ed6140ccf6103))
* **engines:** 移除 engines/__init__ 缺参重复注册（生产元数据污染）+ 守卫与依赖收口 ([a82454e](https://github.com/ReSerendipity/TTS-MultiModel/commit/a82454e3110350ef356c6b52255375cf377cc4a5))
* **engines:** 预热绕开串行队列与用户请求并发 → CUDA device-side assert（已定位并修） ([afd98b1](https://github.com/ReSerendipity/TTS-MultiModel/commit/afd98b15e7ad96e72ac9cabf460827a2f96fba7e))
* **f6:** 执行 D 批隔离 15 条 needs_manual（主表 333→318，回滚实测通过） ([e126584](https://github.com/ReSerendipity/TTS-MultiModel/commit/e1265846f678ce84adb5c2d395103b0cb1aa4319))
* **frontend,dist:** 侧栏换页竞态 + 正文字体栈，并把分发负载钉进 CI ([f38baa3](https://github.com/ReSerendipity/TTS-MultiModel/commit/f38baa307a5790917e96d133fea0938a0205ea99))
* **frontend,dist:** 侧栏换页竞态与正文字体栈，并把分发负载钉进 CI ([4b1e0d5](https://github.com/ReSerendipity/TTS-MultiModel/commit/4b1e0d5121740fc053232338d43685bd04343148))
* **generate:** 修四处生成路径缺陷并补异常场景用例，纠正 mypy 基线口径 ([fb4f3f7](https://github.com/ReSerendipity/TTS-MultiModel/commit/fb4f3f77354b2acf37f5511b5c985fb8c7f67c31))
* **githooks:** check-engine-specs 按引擎粒度分级 —— 部分权重开发机不再结构性假红 ([#174](https://github.com/ReSerendipity/TTS-MultiModel/issues/174)) ([cf9cd65](https://github.com/ReSerendipity/TTS-MultiModel/commit/cf9cd65fd2ddd0b20b681f5af6cc562582246f93))
* **githooks:** pre-push 门禁 fail-closed —— 编码断言 + 业务代码触碰强制 -Full ([#172](https://github.com/ReSerendipity/TTS-MultiModel/issues/172)) ([47f32d7](https://github.com/ReSerendipity/TTS-MultiModel/commit/47f32d78e37c5fd0db796011f88433307558a20b))
* **hooks:** OpenAPI 快照钩子改用可移植解释器入口 ([9ec1ad4](https://github.com/ReSerendipity/TTS-MultiModel/commit/9ec1ad4e55ed0dc32af160bb8f4cce58d736967b))
* **hooks:** pre-commit 分发器支持控制台命令回退（无 venv 时框架仍生效） ([d3931c3](https://github.com/ReSerendipity/TTS-MultiModel/commit/d3931c3fd610e29e1e20595e41d066a300eaccfd))
* **launcher:** 便携钉装自洽修复（真实构建暴露，P1-1 补正） ([c64c4f6](https://github.com/ReSerendipity/TTS-MultiModel/commit/c64c4f672395afdaaa01f8d8d0a8b165f23694de))
* **lint:** mypy 棘轮随 vendor 接入归零新增（override 豁免 + shim setattr 注入） ([c82f995](https://github.com/ReSerendipity/TTS-MultiModel/commit/c82f995411b9ed7d121f81381be6c3b8661f0625))
* **monitor:** get_metrics 快照字典显式标注 dict[str, Any]——修复 [#171](https://github.com/ReSerendipity/TTS-MultiModel/issues/171) 引入的 3 个 mypy 新错（snap 被推断为 dict[str, object]） ([bf66a68](https://github.com/ReSerendipity/TTS-MultiModel/commit/bf66a68b78e31a1377c6de900c748913101ca96c))
* **monitor:** HealthMonitor 共享状态加锁 + 并发守护用例（含一次"测试没有鉴别力"的实测纠正） ([#171](https://github.com/ReSerendipity/TTS-MultiModel/issues/171)) ([e3d0ffb](https://github.com/ReSerendipity/TTS-MultiModel/commit/e3d0ffbefb7cbc95f8728346139b44dd4552a6ea))
* **openai:** tts-1-hd 从必然 500 改成 400 + 出路；smoke 补 2.5 真合成与状态谓词修正 ([02023ba](https://github.com/ReSerendipity/TTS-MultiModel/commit/02023ba33fd61ca11edbc6840c28182fc41e6949))
* **ops:** O4 备份调度注册成文 + O3 切换演练扩多路径 + F8 钩子接线（2026-11-06 整改轮） ([28d41ff](https://github.com/ReSerendipity/TTS-MultiModel/commit/28d41ffc383c54c6b9323346416e5a8d2f8ed021))
* **portability:** 新增路径可移植性自动化检查并登记规范 ([#76](https://github.com/ReSerendipity/TTS-MultiModel/issues/76)) ([7b74367](https://github.com/ReSerendipity/TTS-MultiModel/commit/7b7436707dfc6360c54f019c52122a1b9ed0d8c0))
* **portability:** 路径包含判定归一 8.3 短名，避免打包器把同目录误判为外部 ([55826e5](https://github.com/ReSerendipity/TTS-MultiModel/commit/55826e5f1bba3d619c14e163044c59e09cd6e279))
* **release:** ⑤ 冒烟不再拿 fixture 的假 python.exe 当便携解释器 ([fa87215](https://github.com/ReSerendipity/TTS-MultiModel/commit/fa87215bdb51f9108cdbdfb788f469e01e6aa0c8))
* **release:** config.yaml 从 RP 的 extra-files 摘掉，并给每条自动位加"真能命中"的闸 ([e760590](https://github.com/ReSerendipity/TTS-MultiModel/commit/e760590bc4ee6bbc9a6002c81c2fd2e045bb7c63))
* **release:** config.yaml 从 RP 的 extra-files 摘掉，并给每条自动位加"真能命中"的闸 ([b973070](https://github.com/ReSerendipity/TTS-MultiModel/commit/b973070d54ab0228b8ab9e1ea0e4da7de9a78676))
* **release:** 修复发版链路编码崩溃与 release-please 静默空转 ([5ac1802](https://github.com/ReSerendipity/TTS-MultiModel/commit/5ac18023eb4c34fea0dc7507be863c7c2dcaa43d))
* **release:** 发版链路编码崩溃 + v2.2.2 口径收口 + CodeQL 110 条分诊 ([fc4cada](https://github.com/ReSerendipity/TTS-MultiModel/commit/fc4cadaebc4061c55b7d55d875fa591e49922322))
* **routes:** 通用引擎就绪检查 + 移除上传件本地预览（CodeQL sink 清零） ([995d419](https://github.com/ReSerendipity/TTS-MultiModel/commit/995d419d5985b13c88a2df5e359025d8454d925c))
* **scripts:** pin-cross 门禁不再被一次丢包打死（顺序抓 97 个包 → 并发 + 重试） ([0155ce8](https://github.com/ReSerendipity/TTS-MultiModel/commit/0155ce895cd4571a87db27a969a4e75e420dc0f9))
* **scripts:** 修复 download_models.py 里遗留的 stash 冲突标记 ([2eda5a7](https://github.com/ReSerendipity/TTS-MultiModel/commit/2eda5a7785a95b41b3866e0140a18f3e7cd083e7))
* **security:** CSRF 密钥不可用时拒绝启动（清单已重生成并重签，可正常合并） ([47bceac](https://github.com/ReSerendipity/TTS-MultiModel/commit/47bceac58e5f1e7b6a439a020136731096477551))
* **security:** CSRF 密钥拿不出来时拒绝启动，不再 warning 后无签名继续跑 ([f229ac3](https://github.com/ReSerendipity/TTS-MultiModel/commit/f229ac3dd0f394c0931d685e7e486f2b2c4536b7))
* **security:** CSRF 密钥按 0600 落盘，CodeQL [#1](https://github.com/ReSerendipity/TTS-MultiModel/issues/1) 走"真加固 + 有据抑制"而不是空消音 ([7d76e1c](https://github.com/ReSerendipity/TTS-MultiModel/commit/7d76e1c48835afe3ad7fb807b127d83d8249c790))
* **security:** LoRA 卡片与历史操作按钮改事件闭包接线，消除 onclick 属性注入 ([#99](https://github.com/ReSerendipity/TTS-MultiModel/issues/99)) ([5a8750a](https://github.com/ReSerendipity/TTS-MultiModel/commit/5a8750a9f7ff4f2aadd7a955554893a6c523d765))
* **security:** OpenAI 兼容端点的 voice 不再被用作文件存在性探针 ([0fe4df4](https://github.com/ReSerendipity/TTS-MultiModel/commit/0fe4df4bb8916cd94852935c9564fe809e2537d6))
* **security:** OpenAI 端点 voice 参数存在性探针 + 17 条 path-injection 复核结论 ([9d7cca9](https://github.com/ReSerendipity/TTS-MultiModel/commit/9d7cca981b87fb98bea1f80dfa20556f4d216a11))
* **security:** setuptools A21 分诊登记 + D3 计数连动，补全豁免三处同步 ([ed6c3dc](https://github.com/ReSerendipity/TTS-MultiModel/commit/ed6c3dc0e83a0080854e6c7ac6698307e67461e5))
* **security:** Trivy setuptools 70.3.0 归因误报按 §10.4 登记豁免（带证据链与到期） ([5dd2308](https://github.com/ReSerendipity/TTS-MultiModel/commit/5dd2308811287396c2a9a904744b4809178f48cf))
* **security:** updateLoraInfo 信息面板同源裸插值收口（[#99](https://github.com/ReSerendipity/TTS-MultiModel/issues/99) UI 验证中发现） ([5349fe1](https://github.com/ReSerendipity/TTS-MultiModel/commit/5349fe1137c0cc430ed5ad67e9048fe025ef3677))
* **security:** wheel 漏打完整性清单三件套，且 enforce 开着没清单时静默跳过自检 ([a6fb119](https://github.com/ReSerendipity/TTS-MultiModel/commit/a6fb119be6e1a3a743056c025af03caa239eb738))
* **security:** wheel 补齐完整性清单三件套；enforce 开着却没清单改为拒绝启动 ([295710b](https://github.com/ReSerendipity/TTS-MultiModel/commit/295710b829928b9954b10b9833f5e6f2097b58f8))
* **security:** 封死音色嵌入读路径越界并建 CodeQL 110 条告警分诊表 ([b4e72a2](https://github.com/ReSerendipity/TTS-MultiModel/commit/b4e72a2959fd7cc020736afe109f6f07186ec1d5))
* **security:** 把两道门禁的豁免改成真实生效的版本，并把代价从"3 条"更正为 16 条 ([3b40b46](https://github.com/ReSerendipity/TTS-MultiModel/commit/3b40b463543f2906ccfbd55676d40c245b91d1a9))
* **security:** 显式声明审计字典类型，消掉棘轮多出的那 1 条 mypy 错误 ([236b7c9](https://github.com/ReSerendipity/TTS-MultiModel/commit/236b7c94c51c49f8996faaf82dcde379e55cbd4e))
* **security:** 消解 CodeQL 三处新增 HIGH 告警（DOM-XSS 模式与路径包含） ([158f228](https://github.com/ReSerendipity/TTS-MultiModel/commit/158f2286f31fbac92f563621fc99d6d0229b4b3d))
* **security:** 路径包含性与对外错误面各收敛到一处 ([#155](https://github.com/ReSerendipity/TTS-MultiModel/issues/155)) ([a0fefb3](https://github.com/ReSerendipity/TTS-MultiModel/commit/a0fefb3859235ba18237c21a0e3a259492060d6b))
* **security:** 转义 step-audio-editx / voicebox 成功页的请求可控插值 ([#153](https://github.com/ReSerendipity/TTS-MultiModel/issues/153)) ([d525b01](https://github.com/ReSerendipity/TTS-MultiModel/commit/d525b011c248b832c5108a2c68feda8514f8ec2d))
* **security:** 错误消息脱敏补上四条领域异常分支 ([f55dfb5](https://github.com/ReSerendipity/TTS-MultiModel/commit/f55dfb572aee9aeef1f289e668e9395061fdef55))
* **security:** 错误脱敏补上四条领域异常分支 ([4e46a83](https://github.com/ReSerendipity/TTS-MultiModel/commit/4e46a8394f4e1233c1b205c359a10b1fc150a4b7))
* **server:** type ssl_kwargs as dict[str, Any] for uvicorn kwargs unpack ([9f994dd](https://github.com/ReSerendipity/TTS-MultiModel/commit/9f994dd5ebb7114f9f2b988b355aa94731355a67))
* **sre:** D-2 降级链修复（自动降级+edge-tts 直连路由+守卫放宽）+ D-1/AGENTS 决策登记（阶段4） ([036e78b](https://github.com/ReSerendipity/TTS-MultiModel/commit/036e78b6e092da36e88b056055172f5ee22ca05e))
* **sre:** 回滚脚本兼容 merge 提交 + Bus Factor 登记 + 回滚版本位硬停断言（阶段3） ([019436a](https://github.com/ReSerendipity/TTS-MultiModel/commit/019436a15e6d8b09edd2d30c4964f2e7417cd31d))
* **streaming:** 空参考音频路径按未提供处理 ([db43beb](https://github.com/ReSerendipity/TTS-MultiModel/commit/db43beb1bae9a7a36fad7b4a3fac557fb4b1cfde))
* **streaming:** 统一 wireGenerationResult 接线入口并新增 /api/audio 音频路由 ([#65](https://github.com/ReSerendipity/TTS-MultiModel/issues/65)) ([5db34b8](https://github.com/ReSerendipity/TTS-MultiModel/commit/5db34b8dc7dfcd8c4811ae424ca58bb4aac22ae4))
* **training:** lora_card artifacts 路径校验改双风格（POSIX+Windows） ([17f1f3e](https://github.com/ReSerendipity/TTS-MultiModel/commit/17f1f3eb9c3bd2be27dcae3dec59cfb89c721439))
* **ui:** [#130](https://github.com/ReSerendipity/TTS-MultiModel/issues/130) —— 16 处（不是 7 处）内联事件属性不再把服务器值拼进 JS 字符串，加一条全仓闸 ([c7cf76d](https://github.com/ReSerendipity/TTS-MultiModel/commit/c7cf76d53f92fc626931af16daa1a3de8c26b995))
* **ui:** 16 处内联事件属性不再把服务器值拼进 JS 字符串，改成 data-* + 事件委托（[#130](https://github.com/ReSerendipity/TTS-MultiModel/issues/130)） ([45bd176](https://github.com/ReSerendipity/TTS-MultiModel/commit/45bd176fb0f89c2d7cebbf900ccae68c4b199549))
* **ui:** 下载管理页不再被首页标签内容覆盖 ([36eabf1](https://github.com/ReSerendipity/TTS-MultiModel/commit/36eabf11b73581f12797e919229c36d1393abe28))
* **ui:** 切页脏表单守卫改走页内 ConfirmDialog——window.confirm 渲染在宿主层 ([8bec22e](https://github.com/ReSerendipity/TTS-MultiModel/commit/8bec22e3ee62c2b5909f52b3256a7c8bf39b68a0))
* **ui:** 历史表原地刷新后全空——renderRows 把记录 id 当文件名传 inferEngine ([5b7ac26](https://github.com/ReSerendipity/TTS-MultiModel/commit/5b7ac2672e99c5f63e454d89282b06eae7aaa4fa))
* **ui:** 引导卡片双向夹紧到视口 + 关于页版本改动态（tabs 上下文补 app_version） ([5134727](https://github.com/ReSerendipity/TTS-MultiModel/commit/5134727371d7e9801394fea3886bcc5c027a0f42))
* **ui:** 隐藏面板里的授权勾选框摘除 required——persona 路径从 UI 整条发不出请求 ([583e285](https://github.com/ReSerendipity/TTS-MultiModel/commit/583e285e6a58ddda98abd4da68e032ed40362e16))
* **voice:** 指纹改用 sha256 修复 bandit B324 ([8e569cd](https://github.com/ReSerendipity/TTS-MultiModel/commit/8e569cdf208d44b53d0bdd9afe6ae87ed9ec8d2c))
* 引擎直切 503（[#84](https://github.com/ReSerendipity/TTS-MultiModel/issues/84)）与 onclick 属性 XSS（[#99](https://github.com/ReSerendipity/TTS-MultiModel/issues/99)） ([9a6181a](https://github.com/ReSerendipity/TTS-MultiModel/commit/9a6181af8471c24ecfe927c665554f832f94402e))
* 消除硬编码本机绝对路径，新增路径可移植性规范 ([#75](https://github.com/ReSerendipity/TTS-MultiModel/issues/75)) ([c747a4f](https://github.com/ReSerendipity/TTS-MultiModel/commit/c747a4f772e3c776dc0b037e5247da4a67a0d8e2))


### Documentation

* archive dated drill and remediation records into _archive ([8999597](https://github.com/ReSerendipity/TTS-MultiModel/commit/8999597ff2f10cd7b1cb65d8dfab96c44718a4cb))
* CHANGELOG Unreleased 补钉装自洽修复与 shebang 清理两条 ([df52492](https://github.com/ReSerendipity/TTS-MultiModel/commit/df524923a558f03284163622579e6d800da44d01))
* **changelog:** 补 [Unreleased] 收录发版后未推送条目 ([d45a4d1](https://github.com/ReSerendipity/TTS-MultiModel/commit/d45a4d112701f19e9bf8eb0684ed7971b59fe0bf))
* **cli:** 补全 CLI 使用文档并统一入口名 + §8 旧位规则清理 ([#193](https://github.com/ReSerendipity/TTS-MultiModel/issues/193)) ([fdb5c11](https://github.com/ReSerendipity/TTS-MultiModel/commit/fdb5c11468ca5d81070b53e7f0b13ea74178e449))
* **dod:** 验收勾选项改绑仓内可判定依据，不再要求读者打开不入库的文件 ([324294a](https://github.com/ReSerendipity/TTS-MultiModel/commit/324294a121dcc4d3d94242da2525f65db9af59fa))
* **engines:** Breeze TTS 2 文档与 i18n 补全 + 引擎导入深度修复 ([5ee32c4](https://github.com/ReSerendipity/TTS-MultiModel/commit/5ee32c47c29df8271fbfa165bbfd215bbe36f164))
* **ledger:** 公开台账脱敏本机路径并补迁移记录；dependabot 补冷却期 ([6ecb58e](https://github.com/ReSerendipity/TTS-MultiModel/commit/6ecb58e7ac613125be77c17b27ece773cb45e88c))
* **ledger:** 公开台账脱敏本机路径并补迁移记录；dependabot 补冷却期 ([92bcf55](https://github.com/ReSerendipity/TTS-MultiModel/commit/92bcf557bbaeb4e78e34b3d3023878d5122111e1))
* **ledger:** 补记 lock/venv 漂移判据与 PPA 脆弱性（[#210](https://github.com/ReSerendipity/TTS-MultiModel/issues/210) [#211](https://github.com/ReSerendipity/TTS-MultiModel/issues/211)） ([92c61ea](https://github.com/ReSerendipity/TTS-MultiModel/commit/92c61ea89e29ed92c31129c68252bb192aa84a1b))
* **ledger:** 补记 Trivy setuptools 归因误报取证链（[#212](https://github.com/ReSerendipity/TTS-MultiModel/issues/212)） ([490e561](https://github.com/ReSerendipity/TTS-MultiModel/commit/490e561b24ee37149e6a9d2f25e3e713e27312db))
* **ledger:** 补记安装器只在本地构建（[#204](https://github.com/ReSerendipity/TTS-MultiModel/issues/204)） ([db0e84f](https://github.com/ReSerendipity/TTS-MultiModel/commit/db0e84f4153d3a3960c627ae2c2e4b16a394eabc))
* **ledger:** 补记端点旧名重定向兜底与 worktree 残留（[#208](https://github.com/ReSerendipity/TTS-MultiModel/issues/208) [#209](https://github.com/ReSerendipity/TTS-MultiModel/issues/209)） ([37cae1d](https://github.com/ReSerendipity/TTS-MultiModel/commit/37cae1d4b5c839da295e6d7371d6567879b1a1c8))
* **readme:** add real web UI screenshots ([0814a47](https://github.com/ReSerendipity/TTS-MultiModel/commit/0814a47d0ba37c0ff131e5752b5816891ddaa27a))
* **readme:** add real web UI screenshots ([0c3e66f](https://github.com/ReSerendipity/TTS-MultiModel/commit/0c3e66fad355560dc4f1fd2f7c3e7506dc73f773))
* **readme:** bilingual showcase with real screenshots ([20d737f](https://github.com/ReSerendipity/TTS-MultiModel/commit/20d737fa7fe9b07a4bbf2b4b7105eaa8aa93359f))
* **readme:** bilingual showcase with real screenshots ([a299c72](https://github.com/ReSerendipity/TTS-MultiModel/commit/a299c72abb77e9fbe878699c0c9bac5e76c3ddf0))
* **readme:** Demo 段接上真实存在的 6 张界面截图 ([2b64e8c](https://github.com/ReSerendipity/TTS-MultiModel/commit/2b64e8c94c7ea39c6f2a5902b453e33211a3b2df))
* **readme:** Docker 示例 tag 同步 2.6.0，注明以 config.yaml version 为准 ([a7f1097](https://github.com/ReSerendipity/TTS-MultiModel/commit/a7f10970d6d5b5b45c55dc760cc978a34aa50803))
* **readme:** Docker 部署补充 GHCR 镜像拉取（对齐已有发布） ([e2ee36f](https://github.com/ReSerendipity/TTS-MultiModel/commit/e2ee36fe01e7e82f56cf065c22522325b7c10ccf))
* **readme:** fix contributing link ([c017b6c](https://github.com/ReSerendipity/TTS-MultiModel/commit/c017b6c19381ee1284f7f3bdc265d6b82ede5c39))
* **readme:** README 对外/对内双版本更新（§8） ([a91b1a5](https://github.com/ReSerendipity/TTS-MultiModel/commit/a91b1a5e524f527e50ab675d40c9603b251a17cb))
* **readme:** remove demo-only screenshots and Pages demo link ([175c9fb](https://github.com/ReSerendipity/TTS-MultiModel/commit/175c9fb2e3e093e863fd7cd5f6b2f3b39374a502))
* **readme:** remove demo-only screenshots and Pages demo link ([769d2c9](https://github.com/ReSerendipity/TTS-MultiModel/commit/769d2c964ef8c1b59b5b018acaae4ec8b8590384))
* **readme:** retake screenshots after onboarding ([#221](https://github.com/ReSerendipity/TTS-MultiModel/issues/221)) ([b1f1993](https://github.com/ReSerendipity/TTS-MultiModel/commit/b1f1993b18d0b0cdf03cc176d3740ae24b173a99))
* **readme:** serve images via jsDelivr CDN ([d2a64c6](https://github.com/ReSerendipity/TTS-MultiModel/commit/d2a64c6c338ac2897e7cd3f24b010b419256a66f))
* **readme:** serve images via jsDelivr CDN ([cef8d85](https://github.com/ReSerendipity/TTS-MultiModel/commit/cef8d85c5e25ddbe9dbfd9d7b64e3c4b2712538a))
* **readme:** version showcase image filenames to bypass stale CDN cache ([#222](https://github.com/ReSerendipity/TTS-MultiModel/issues/222)) ([0e93045](https://github.com/ReSerendipity/TTS-MultiModel/commit/0e93045b463815547b315f930a31f39f32ac4a95))
* **readme:** version showcase image filenames to bypass stale CDN cache ([#222](https://github.com/ReSerendipity/TTS-MultiModel/issues/222)) ([1710e14](https://github.com/ReSerendipity/TTS-MultiModel/commit/1710e148cc5c3dc721a85ecfb7ef49bd72d15208))
* **readme:** 修正 GHCR 镜像 tag 为最新已发布版本 ([2f966e9](https://github.com/ReSerendipity/TTS-MultiModel/commit/2f966e94eca32b3f5e7df3088f78ed4d0baebfa0))
* **readme:** 公开仓库向重写（五引擎定位、API 与许可表对齐） ([e90b790](https://github.com/ReSerendipity/TTS-MultiModel/commit/e90b790dd92189e90e8df971c089c1569ec46c6f))
* **readme:** 增加治理规范引用 ([aa94e11](https://github.com/ReSerendipity/TTS-MultiModel/commit/aa94e11513b3f756c40578d276963945e3dd0b60))
* **readme:** 架构 SVG 补 Breeze TTS 2 引擎并换带日期新名（§8.1.2/§8.1.4） ([d4d71aa](https://github.com/ReSerendipity/TTS-MultiModel/commit/d4d71aad9d1880973dd64262040cc78f5c43f0c6))
* **readme:** 英文商用 FAQ 补 Breeze TTS 2 非商用许可提示（与中文版对齐） ([404621c](https://github.com/ReSerendipity/TTS-MultiModel/commit/404621c6503568775ea07d419e15385c95ed530a))
* **readme:** 补充使用边界与合成内容标识说明 ([8be341b](https://github.com/ReSerendipity/TTS-MultiModel/commit/8be341b752126aec7e86d2e8f35fb9b59b7ad85b))
* **readme:** 补充桌面单文件安装包入口 ([bcba335](https://github.com/ReSerendipity/TTS-MultiModel/commit/bcba33502c25b4607567e208c81dc48c6b58dab5))
* **readme:** 首次引导图改为走完四步后的工作台实况（§8.1.4） ([19ca8bb](https://github.com/ReSerendipity/TTS-MultiModel/commit/19ca8bbebcafa9c41a634aed7b40ba24d3ae436a))
* **security:** §7b 复算结果落成账（复算不等于能覆盖真锁）+ 排障产物 ignore ([1500105](https://github.com/ReSerendipity/TTS-MultiModel/commit/15001058c28a6e873f63d5a7471865941c453a1c))
* **security:** post-migration exemption review — retire 18 of 20 pip-audit ignores ([8a0851d](https://github.com/ReSerendipity/TTS-MultiModel/commit/8a0851da8efc1abfd36e6303867951635da61ef8))
* **security:** post-migration exemption review — retire 18 of 20 pip-audit ignores ([c71c6f5](https://github.com/ReSerendipity/TTS-MultiModel/commit/c71c6f5fef20aea1dbba6618ca117852ebf49309))
* **security:** 把 §7b 的复算结果落成账（①②③ 已跑完，只差 ④ 真装） ([bd66d54](https://github.com/ReSerendipity/TTS-MultiModel/commit/bd66d54eb2aee4fd18f821cdfb96f27424136528))
* **security:** 登记 dependabot 4 漏洞处置（A17/A18，均需人工决策） ([7b516d3](https://github.com/ReSerendipity/TTS-MultiModel/commit/7b516d39cba4d840268fdbdc3eaf780c0e9ed19b))
* **template:** sync screenshot provenance section from org PR template ([#231](https://github.com/ReSerendipity/TTS-MultiModel/issues/231)) ([285f891](https://github.com/ReSerendipity/TTS-MultiModel/commit/285f89178e93a2bc095f98a1026af75eb77004a8))
* **todo:** 归档 10 个已闭环段至 _archive（§18.4 A 轨） ([5f8ee67](https://github.com/ReSerendipity/TTS-MultiModel/commit/5f8ee674bf47251f2c22ca6b24da43801077a995))
* 修订 README 并补充内部文档（README.internal.md） ([#176](https://github.com/ReSerendipity/TTS-MultiModel/issues/176)) ([dacd859](https://github.com/ReSerendipity/TTS-MultiModel/commit/dacd859e725c8925c56b14d62d017acf682b3156))
* 整理文档并建立 docs/INDEX.md（WO-DOC-B01） ([b09f15c](https://github.com/ReSerendipity/TTS-MultiModel/commit/b09f15c882e9da20b94ac87ba14dc18f8a80aa50))
* 新增 ARCHITECTURE.md（§12.5 通用工程件） ([4097440](https://github.com/ReSerendipity/TTS-MultiModel/commit/4097440bc01e8df5b0f29c903684303747e80250))
* 桌面分发与安全加固 P0-P2 落地同步（CHANGELOG Unreleased） ([1e3d2e9](https://github.com/ReSerendipity/TTS-MultiModel/commit/1e3d2e9fb5622f3a5ae8a9ee0da0a9ab678beeae))
* 治理执行总结入库（钩子四级回退 / 日志落点 / 约定速查） ([223ea48](https://github.com/ReSerendipity/TTS-MultiModel/commit/223ea48bd0371f0bdf6ad67c3d46c5ea989b493f))
* 统一安全披露渠道并对齐 version.json 发布日期 ([#66](https://github.com/ReSerendipity/TTS-MultiModel/issues/66)) ([59fec43](https://github.com/ReSerendipity/TTS-MultiModel/commit/59fec437dfdef9ed4cdf2f6f967f8ba98b2fb440))
* 迁移 183 篇本地文档至 local、ADR 入库与 SKILL 收敛 ([34ef17f](https://github.com/ReSerendipity/TTS-MultiModel/commit/34ef17fa8bbd649c1b437a3adeaa01982c9a31e2))

## [2.11.2](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.11.1...v2.11.2) (2026-11-19)


### Bug Fixes

* **docker:** 两阶段 ensurepip 后升级 setuptools&gt;=78.1.1，消 Trivy HIGH ([6006254](https://github.com/ReSerendipity/TTS-MultiModel/commit/600625478924ed5426e34b6931660ec9bd14fb3a))
* **security:** setuptools A21 分诊登记 + D3 计数连动，补全豁免三处同步 ([ed6c3dc](https://github.com/ReSerendipity/TTS-MultiModel/commit/ed6c3dc0e83a0080854e6c7ac6698307e67461e5))
* **security:** Trivy setuptools 70.3.0 归因误报按 §10.4 登记豁免（带证据链与到期） ([5dd2308](https://github.com/ReSerendipity/TTS-MultiModel/commit/5dd2308811287396c2a9a904744b4809178f48cf))


### Documentation

* **ledger:** 补记 Trivy setuptools 归因误报取证链（[#212](https://github.com/ReSerendipity/TTS-MultiModel/issues/212)） ([490e561](https://github.com/ReSerendipity/TTS-MultiModel/commit/490e561b24ee37149e6a9d2f25e3e713e27312db))
* **todo:** 归档 10 个已闭环段至 _archive（§18.4 A 轨） ([5f8ee67](https://github.com/ReSerendipity/TTS-MultiModel/commit/5f8ee674bf47251f2c22ca6b24da43801077a995))

## [2.11.1](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.11.0...v2.11.1) (2026-11-18)


### Bug Fixes

* **downloads:** 运行时检测优先识别 `bootstrap/python` 嵌套解释器，并要求 `site-packages/torch` 真实存在，修复状态页显示“未安装环境”或“已安装”但实际无 torch 的问题；卸载 bootstrap 子树时只清理 torch 家族与 RUNTIME.json，不删除正在使用的解释器
* **installer:** `setup.nsi` 的 OutFile 改为跟随 `APP_VERSION`，避免版本升级后仍产出旧文件名

## [2.11.0](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.10.0...v2.11.0) (2026-11-18)


### Features

* **downloads:** 模型下载默认改为魔搭官方公开仓优先，HF 镜像仅兜底；运行时改指公开仓 `ReSerendipity/TTSMultiModel-Runtime`（cu132 / torch 2.13.0，支持 sm_120）
* **brand:** 紫色图标补白色圆角底 ([46c6939](https://github.com/ReSerendipity/TTS-MultiModel/commit/46c6939f5ff255f6b84a86532a97ed25fde45430))


### Bug Fixes

* **bundle:** torch 残留判定只看顶层 site-packages\\torch ([ad419d9](https://github.com/ReSerendipity/TTS-MultiModel/commit/ad419d9c5194d0cc5d902f0df00548abcdb5730f))
* **deps:** pillow 12.3.0 → 13.0.0 整组迁移（lock + 便携钉装同批） ([a3c5fc5](https://github.com/ReSerendipity/TTS-MultiModel/commit/a3c5fc5030b681024f0dd2efe60c35c9b66c1db8))
* **desktop:** 壳更新端点与示例头部正名为现仓名 TTS-MultiModel ([82976b4](https://github.com/ReSerendipity/TTS-MultiModel/commit/82976b4bf0822edd5eac79dacae6d5bc2f88b3fc))
* **desktop:** 引导运行库优先使用 bootstrap/python 嵌套解释器 ([0c5c7f1](https://github.com/ReSerendipity/TTS-MultiModel/commit/0c5c7f115c2e8bd8d2b32f23632475127dc48b17))
* **docker:** Python 3.12 获取链弃 deadsnakes PPA，改 PBS 钉版 + SHA256SUMS 校验 ([f252ee8](https://github.com/ReSerendipity/TTS-MultiModel/commit/f252ee89fa481010ff3ea3fbed85a871239e86c3))
* **ui:** 下载管理页不再被首页标签内容覆盖 ([36eabf1](https://github.com/ReSerendipity/TTS-MultiModel/commit/36eabf11b73581f12797e919229c36d1393abe28))


### Documentation

* **changelog:** 补 [Unreleased] 收录发版后未推送条目 ([d45a4d1](https://github.com/ReSerendipity/TTS-MultiModel/commit/d45a4d112701f19e9bf8eb0684ed7971b59fe0bf))
* **ledger:** 公开台账脱敏本机路径并补迁移记录；dependabot 补冷却期 ([6ecb58e](https://github.com/ReSerendipity/TTS-MultiModel/commit/6ecb58e7ac613125be77c17b27ece773cb45e88c))
* **ledger:** 公开台账脱敏本机路径并补迁移记录；dependabot 补冷却期 ([92bcf55](https://github.com/ReSerendipity/TTS-MultiModel/commit/92bcf557bbaeb4e78e34b3d3023878d5122111e1))
* **ledger:** 补记 lock/venv 漂移判据与 PPA 脆弱性（[#210](https://github.com/ReSerendipity/TTS-MultiModel/issues/210) [#211](https://github.com/ReSerendipity/TTS-MultiModel/issues/211)） ([92c61ea](https://github.com/ReSerendipity/TTS-MultiModel/commit/92c61ea89e29ed92c31129c68252bb192aa84a1b))
* **ledger:** 补记安装器只在本地构建（[#204](https://github.com/ReSerendipity/TTS-MultiModel/issues/204)） ([db0e84f](https://github.com/ReSerendipity/TTS-MultiModel/commit/db0e84f4153d3a3960c627ae2c2e4b16a394eabc))
* **ledger:** 补记端点旧名重定向兜底与 worktree 残留（[#208](https://github.com/ReSerendipity/TTS-MultiModel/issues/208) [#209](https://github.com/ReSerendipity/TTS-MultiModel/issues/209)） ([37cae1d](https://github.com/ReSerendipity/TTS-MultiModel/commit/37cae1d4b5c839da295e6d7371d6567879b1a1c8))
* **readme:** 补充桌面单文件安装包入口 ([bcba335](https://github.com/ReSerendipity/TTS-MultiModel/commit/bcba33502c25b4607567e208c81dc48c6b58dab5))

## [Unreleased]

### Added

* **品牌视觉**：桌面壳图标补白色圆角底，浅色主题配色统一。（`acfeaad`）

### Fixed

* **下载管理页**不再被首页标签内容覆盖（z-index 层级）。（`cb4050c`）
* **引导运行库**优先使用 `bootstrap/python` 嵌套解释器，修复便携包内引导失败。（`680bc1f`）
* **桌面壳更新端点**与 `.env.example` 头部正名为现仓名 `TTS-MultiModel`（旧下划线名依赖 GitHub 重定向兜底，见审查 2026-11-18 F-T1）。

## [2.10.0](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.9.0...v2.10.0) (2026-11-15)


### Features

* **backup:** O4 覆盖边界 —— 备份集从「只有 history.db」变成整集（密钥/版本库/审计日志）并如实记账缺项 ([9fe6986](https://github.com/ReSerendipity/TTS-MultiModel/commit/9fe698683f525cb068b2e5049d65ecb2a88dba84))
* **desktop:** 原生标题栏 + 单文件安装包 ([17e8b28](https://github.com/ReSerendipity/TTS-MultiModel/commit/17e8b28745f703766e0a576df5031a447ad37e52))
* **desktop:** 瘦包 + 程序内下载管理（引导态真机口径） ([a24c44d](https://github.com/ReSerendipity/TTS-MultiModel/commit/a24c44d65fc593a6310ec15c94f32d0765f27165))
* **downloads:** 模型清单（官方源）+ 修复模型下载失败误报 ([6384d48](https://github.com/ReSerendipity/TTS-MultiModel/commit/6384d481ac296b27df81d0cd7584d0f75716b821))
* **downloads:** 环境包产线（runtime-v1）+ 清单更新 ([cb6f31d](https://github.com/ReSerendipity/TTS-MultiModel/commit/cb6f31d86ebaf798ec5d0292a3a2344aeefbc73c))
* **f6:** 未检行分类/隔离预案/回滚断言脚本与 B19/B25/B28 决策口径回写 ([e63e517](https://github.com/ReSerendipity/TTS-MultiModel/commit/e63e517d54f923db54799b83f29ec6f31a556614))
* **ops:** O4 备份链路可修半边——F3 死路径退役、覆盖可判定、调度登记产物（阶段 9） ([56ea027](https://github.com/ReSerendipity/TTS-MultiModel/commit/56ea0279296bdc43a045bbc5bc0299869ebfa2de))
* **runtime:** 安装模式切「在线拉官方索引」，不再托管 GB 级环境包 ([2faeb91](https://github.com/ReSerendipity/TTS-MultiModel/commit/2faeb9100562451dfce5de128b6f52f2b3dc2d19))
* **script:** 剧本 Schema 接入生成流程与说话人感知分块 ([7c8a239](https://github.com/ReSerendipity/TTS-MultiModel/commit/7c8a239cc92909d2343be71bb3db8dcfb4ca2313))
* **text:** 分块支持 token 预算与受保护片段 ([1017752](https://github.com/ReSerendipity/TTS-MultiModel/commit/10177525d719fea1ec92265e5e8c9310d35fb00c))
* **tts:** 段内增量流式与引擎注册表单事实源 ([2d8b77d](https://github.com/ReSerendipity/TTS-MultiModel/commit/2d8b77dc91949a74343f3f045ffe2089505b0926))
* **ui:** 流式边收边播与联合进度 ([f6102a2](https://github.com/ReSerendipity/TTS-MultiModel/commit/f6102a2777b043a75166910cfb829496409cef9e))


### Bug Fixes

* **build:** 打包时显式补拷完整性公钥进卷 ([f5f22d0](https://github.com/ReSerendipity/TTS-MultiModel/commit/f5f22d01b8fb5b6569322a98cae0c936d9b7f6f6))
* **ci+tests:** build-release 固定 tag 检出防错版资产 + 两处 flaky 用例根治 ([e31664a](https://github.com/ReSerendipity/TTS-MultiModel/commit/e31664a01dd103a743b6fa9693bf07db70541c18))
* **ci+tests:** build-release 固定 tag 检出防错版资产 + 两处 flaky 用例根治 ([49332cc](https://github.com/ReSerendipity/TTS-MultiModel/commit/49332ccb23431925c88499728550bd716aada68e))
* **ci:** training-extra hub 上界随 AI 栈迁移改 &lt;2.0 ([daa60fe](https://github.com/ReSerendipity/TTS-MultiModel/commit/daa60fe7486b0cedf95f5a3edbdfe879330788d8))
* **config:** vram_gb/ram_gb 放宽为 ge=0 修复 F4 校验回退（无权重引擎 0 值为真实语义） ([cabed0f](https://github.com/ReSerendipity/TTS-MultiModel/commit/cabed0fb628c1ce093c533865d5607ea59155ddb))
* **deps:** G4③ 三份依赖清单的红闭环，并把闸搬进 pytest（脚本被 gitignore，CI 从没跑过） ([1a5b766](https://github.com/ReSerendipity/TTS-MultiModel/commit/1a5b76684e22d8e94a0131041bfa727fa699e82b))
* **desktop:** 升级 zip 至 9.3.0 并关闭 updater 插件 zip feature，消除 Trivy CRITICAL CVE-2026-115905 ([2d48405](https://github.com/ReSerendipity/TTS-MultiModel/commit/2d484051cc68c43c4ca8824140171c7e125146a0))
* **desktop:** 统一自适应 CSRF 优雅关闭并补齐壳命令清单 ([b2baed4](https://github.com/ReSerendipity/TTS-MultiModel/commit/b2baed4f2dffc0f729f422394e184e6a3f504a1e))
* **docs:** F7 文档解释器入口改指仓库唯一解析入口 + F8 钩子漂移登记（阶段 13） ([20d13d6](https://github.com/ReSerendipity/TTS-MultiModel/commit/20d13d647cbd18cd086eae18102454fdc1e15af0))
* **engines:** backfill transformers 4.52 symbols so IndexTTS 2.5 runs on 5.20.2 ([ba78502](https://github.com/ReSerendipity/TTS-MultiModel/commit/ba7850212903887e25f4b5c6d0237707fff76e55))
* **engines:** extend indextts_tf_compat shim for transformers 5.20.2 ([ddee738](https://github.com/ReSerendipity/TTS-MultiModel/commit/ddee738ee83eac713084015d177e4ce6d59d9cc0))
* **engines:** support 4.x check_model_inputs form for breeze vendor on 5.20.2 ([dd19417](https://github.com/ReSerendipity/TTS-MultiModel/commit/dd19417be928a22041f6afbbd890d61b967aed80))
* **f6:** 执行 D 批隔离 15 条 needs_manual（主表 333→318，回滚实测通过） ([e126584](https://github.com/ReSerendipity/TTS-MultiModel/commit/e1265846f678ce84adb5c2d395103b0cb1aa4319))
* **generate:** 修四处生成路径缺陷并补异常场景用例，纠正 mypy 基线口径 ([fb4f3f7](https://github.com/ReSerendipity/TTS-MultiModel/commit/fb4f3f77354b2acf37f5511b5c985fb8c7f67c31))
* **ops:** O4 备份调度注册成文 + O3 切换演练扩多路径 + F8 钩子接线（2026-11-06 整改轮） ([28d41ff](https://github.com/ReSerendipity/TTS-MultiModel/commit/28d41ffc383c54c6b9323346416e5a8d2f8ed021))
* **scripts:** 修复 download_models.py 里遗留的 stash 冲突标记 ([2eda5a7](https://github.com/ReSerendipity/TTS-MultiModel/commit/2eda5a7785a95b41b3866e0140a18f3e7cd083e7))
* **server:** type ssl_kwargs as dict[str, Any] for uvicorn kwargs unpack ([9f994dd](https://github.com/ReSerendipity/TTS-MultiModel/commit/9f994dd5ebb7114f9f2b988b355aa94731355a67))
* **sre:** D-2 降级链修复（自动降级+edge-tts 直连路由+守卫放宽）+ D-1/AGENTS 决策登记（阶段4） ([036e78b](https://github.com/ReSerendipity/TTS-MultiModel/commit/036e78b6e092da36e88b056055172f5ee22ca05e))
* **sre:** 回滚脚本兼容 merge 提交 + Bus Factor 登记 + 回滚版本位硬停断言（阶段3） ([019436a](https://github.com/ReSerendipity/TTS-MultiModel/commit/019436a15e6d8b09edd2d30c4964f2e7417cd31d))
* **streaming:** 空参考音频路径按未提供处理 ([db43beb](https://github.com/ReSerendipity/TTS-MultiModel/commit/db43beb1bae9a7a36fad7b4a3fac557fb4b1cfde))
* **voice:** 指纹改用 sha256 修复 bandit B324 ([8e569cd](https://github.com/ReSerendipity/TTS-MultiModel/commit/8e569cdf208d44b53d0bdd9afe6ae87ed9ec8d2c))


### Documentation

* archive dated drill and remediation records into _archive ([8999597](https://github.com/ReSerendipity/TTS-MultiModel/commit/8999597ff2f10cd7b1cb65d8dfab96c44718a4cb))
* **readme:** 架构 SVG 补 Breeze TTS 2 引擎并换带日期新名（§8.1.2/§8.1.4） ([d4d71aa](https://github.com/ReSerendipity/TTS-MultiModel/commit/d4d71aad9d1880973dd64262040cc78f5c43f0c6))
* **readme:** 补充使用边界与合成内容标识说明 ([8be341b](https://github.com/ReSerendipity/TTS-MultiModel/commit/8be341b752126aec7e86d2e8f35fb9b59b7ad85b))
* **readme:** 首次引导图改为走完四步后的工作台实况（§8.1.4） ([19ca8bb](https://github.com/ReSerendipity/TTS-MultiModel/commit/19ca8bbebcafa9c41a634aed7b40ba24d3ae436a))
* **security:** post-migration exemption review — retire 18 of 20 pip-audit ignores ([8a0851d](https://github.com/ReSerendipity/TTS-MultiModel/commit/8a0851da8efc1abfd36e6303867951635da61ef8))
* **security:** post-migration exemption review — retire 18 of 20 pip-audit ignores ([c71c6f5](https://github.com/ReSerendipity/TTS-MultiModel/commit/c71c6f5fef20aea1dbba6618ca117852ebf49309))
* **template:** sync screenshot provenance section from org PR template ([#231](https://github.com/ReSerendipity/TTS-MultiModel/issues/231)) ([285f891](https://github.com/ReSerendipity/TTS-MultiModel/commit/285f89178e93a2bc095f98a1026af75eb77004a8))
* 整理文档并建立 docs/INDEX.md（WO-DOC-B01） ([b09f15c](https://github.com/ReSerendipity/TTS-MultiModel/commit/b09f15c882e9da20b94ac87ba14dc18f8a80aa50))
* 新增 ARCHITECTURE.md（§12.5 通用工程件） ([4097440](https://github.com/ReSerendipity/TTS-MultiModel/commit/4097440bc01e8df5b0f29c903684303747e80250))
* 迁移 183 篇本地文档至 local、ADR 入库与 SKILL 收敛 ([34ef17f](https://github.com/ReSerendipity/TTS-MultiModel/commit/34ef17fa8bbd649c1b437a3adeaa01982c9a31e2))

## [2.9.0](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.8.0...v2.9.0) (2026-10-27)


### Features

* **downloads:** 模型下载管理器——framework-only 分发的用户侧产品化 ([8015a98](https://github.com/ReSerendipity/TTS-MultiModel/commit/8015a983bdd6a65af414bea97d86097fce300d71))
* **downloads:** 模型下载管理器（framework-only 口径的用户侧产品化） ([73d7024](https://github.com/ReSerendipity/TTS-MultiModel/commit/73d702467b395d18ac007a7656b5853f4334bf87))


### Bug Fixes

* **engines:** engines/__init__ 缺参覆盖抹脏生产元数据 + IndexTTS 引导收尾 ([140b396](https://github.com/ReSerendipity/TTS-MultiModel/commit/140b396bc7dd03827d148929b76995e4be433085))
* **engines:** 移除 engines/__init__ 缺参重复注册（生产元数据污染）+ 守卫与依赖收口 ([a82454e](https://github.com/ReSerendipity/TTS-MultiModel/commit/a82454e3110350ef356c6b52255375cf377cc4a5))


### Documentation

* **readme:** retake screenshots after onboarding ([#221](https://github.com/ReSerendipity/TTS-MultiModel/issues/221)) ([b1f1993](https://github.com/ReSerendipity/TTS-MultiModel/commit/b1f1993b18d0b0cdf03cc176d3740ae24b173a99))
* **readme:** version showcase image filenames to bypass stale CDN cache ([#222](https://github.com/ReSerendipity/TTS-MultiModel/issues/222)) ([0e93045](https://github.com/ReSerendipity/TTS-MultiModel/commit/0e93045b463815547b315f930a31f39f32ac4a95))
* **readme:** version showcase image filenames to bypass stale CDN cache ([#222](https://github.com/ReSerendipity/TTS-MultiModel/issues/222)) ([1710e14](https://github.com/ReSerendipity/TTS-MultiModel/commit/1710e148cc5c3dc721a85ecfb7ef49bd72d15208))

## [2.8.0](https://github.com/ReSerendipity/TTS-MultiModel/compare/v2.7.0...v2.8.0) (2026-10-26)


### Features

* **engines:** 接入 Breeze TTS 2 引擎（声音设计/克隆/导演/流式/事件标记） ([bb73862](https://github.com/ReSerendipity/TTS-MultiModel/commit/bb73862665f82669be7f3b83a553b6c46f4cd44c))
* **engines:** 接入 Breeze TTS 2 引擎（声音设计/克隆/导演/流式/事件标记）+ 桌面发布包剔模（framework-only） ([4e803e3](https://github.com/ReSerendipity/TTS-MultiModel/commit/4e803e3b983f71bfedb25ad8593bf7953536db9c))


### Bug Fixes

* **ci:** correct attest subject-name to hyphenated lowercase image ref ([1628cff](https://github.com/ReSerendipity/TTS-MultiModel/commit/1628cffe28ef126c09fb1a289ac69f3d7fd7729c))
* **ci:** correct attest subject-name to hyphenated lowercase image ref ([d3b6465](https://github.com/ReSerendipity/TTS-MultiModel/commit/d3b6465f4f484928c991f1acce49680345da82fb))
* **ci:** lowercase GHCR scan ref via bash expansion instead of broken docker tag ([9dcaf8c](https://github.com/ReSerendipity/TTS-MultiModel/commit/9dcaf8cf73e075d49786413d9cf40822945c41ef))
* **ci:** lowercase GHCR scan ref via bash expansion instead of broken docker tag ([4499680](https://github.com/ReSerendipity/TTS-MultiModel/commit/4499680b9bc2060c2ba3712739054f8b0ec1e05e))
* **lint:** mypy 棘轮随 vendor 接入归零新增（override 豁免 + shim setattr 注入） ([c82f995](https://github.com/ReSerendipity/TTS-MultiModel/commit/c82f995411b9ed7d121f81381be6c3b8661f0625))
* **routes:** 通用引擎就绪检查 + 移除上传件本地预览（CodeQL sink 清零） ([995d419](https://github.com/ReSerendipity/TTS-MultiModel/commit/995d419d5985b13c88a2df5e359025d8454d925c))
* **security:** 消解 CodeQL 三处新增 HIGH 告警（DOM-XSS 模式与路径包含） ([158f228](https://github.com/ReSerendipity/TTS-MultiModel/commit/158f2286f31fbac92f563621fc99d6d0229b4b3d))


### Documentation

* **cli:** 补全 CLI 使用文档并统一入口名 + §8 旧位规则清理 ([#193](https://github.com/ReSerendipity/TTS-MultiModel/issues/193)) ([fdb5c11](https://github.com/ReSerendipity/TTS-MultiModel/commit/fdb5c11468ca5d81070b53e7f0b13ea74178e449))
* **engines:** Breeze TTS 2 文档与 i18n 补全 + 引擎导入深度修复 ([5ee32c4](https://github.com/ReSerendipity/TTS-MultiModel/commit/5ee32c47c29df8271fbfa165bbfd215bbe36f164))
* **readme:** add real web UI screenshots ([0814a47](https://github.com/ReSerendipity/TTS-MultiModel/commit/0814a47d0ba37c0ff131e5752b5816891ddaa27a))
* **readme:** add real web UI screenshots ([0c3e66f](https://github.com/ReSerendipity/TTS-MultiModel/commit/0c3e66fad355560dc4f1fd2f7c3e7506dc73f773))
* **readme:** bilingual showcase with real screenshots ([20d737f](https://github.com/ReSerendipity/TTS-MultiModel/commit/20d737fa7fe9b07a4bbf2b4b7105eaa8aa93359f))
* **readme:** bilingual showcase with real screenshots ([a299c72](https://github.com/ReSerendipity/TTS-MultiModel/commit/a299c72abb77e9fbe878699c0c9bac5e76c3ddf0))
* **readme:** fix contributing link ([c017b6c](https://github.com/ReSerendipity/TTS-MultiModel/commit/c017b6c19381ee1284f7f3bdc265d6b82ede5c39))
* **readme:** README 对外/对内双版本更新（§8） ([a91b1a5](https://github.com/ReSerendipity/TTS-MultiModel/commit/a91b1a5e524f527e50ab675d40c9603b251a17cb))
* **readme:** remove demo-only screenshots and Pages demo link ([175c9fb](https://github.com/ReSerendipity/TTS-MultiModel/commit/175c9fb2e3e093e863fd7cd5f6b2f3b39374a502))
* **readme:** remove demo-only screenshots and Pages demo link ([769d2c9](https://github.com/ReSerendipity/TTS-MultiModel/commit/769d2c964ef8c1b59b5b018acaae4ec8b8590384))
* **readme:** serve images via jsDelivr CDN ([d2a64c6](https://github.com/ReSerendipity/TTS-MultiModel/commit/d2a64c6c338ac2897e7cd3f24b010b419256a66f))
* **readme:** serve images via jsDelivr CDN ([cef8d85](https://github.com/ReSerendipity/TTS-MultiModel/commit/cef8d85c5e25ddbe9dbfd9d7b64e3c4b2712538a))
* **readme:** 增加治理规范引用 ([aa94e11](https://github.com/ReSerendipity/TTS-MultiModel/commit/aa94e11513b3f756c40578d276963945e3dd0b60))
* **readme:** 英文商用 FAQ 补 Breeze TTS 2 非商用许可提示（与中文版对齐） ([404621c](https://github.com/ReSerendipity/TTS-MultiModel/commit/404621c6503568775ea07d419e15385c95ed530a))


---

## 历史版本分片

- [`CHANGELOG-2026-part1.md`](CHANGELOG-2026-part1.md)：`v2.2.0` – `v2.7.0`（2026-08～2026-09 及更早条目；2027-01-01 按 §18.4 拆分，只读不再追加）
