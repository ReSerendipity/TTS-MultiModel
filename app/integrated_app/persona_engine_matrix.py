"""音色 × 四主引擎适配矩阵（只读判定）。

契约唯一事实源：``docs/persona-engine-matrix-v1.md``（2026-12-23 冻结，P1=400）。
本模块回答「某个已保存音色能被哪 4 个主引擎、以哪些用法消费」，并给出
``file:line`` 级证据，供 ``GET /api/persona/{name}/engine-matrix`` 使用。

只读约束（硬性，见契约 1.3）：
    - 允许：``load_voice_profile`` / ``compute_voice_fingerprint`` / ``os.stat`` /
      ``os.path.exists`` / ``engine_registry.get_metadata`` / ``is_registered`` /
      ``registry.current_engine`` / ``registry.is_voxcpm_ready``；
    - 禁止：``load_persona_embedding`` / ``resolve_persona_ref`` /
      ``get_engine_instance`` —— 它们会要求模型已加载或落盘 ``.pt``。
      本模块只读状态位，不加载模型、不写盘、不触发推理。
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .config import get_config
from .engine_interface import engine_registry
from .model_registry import registry
from .voice_profile import VoiceProfile, compute_voice_fingerprint

#: 冻结的引擎顺序（契约 2.1：定长 4、顺序固定）。
ENGINE_ORDER: tuple[str, ...] = ("voxcpm2", "indextts2", "indextts20", "breeze-tts2")

#: 冻结的用法枚举顺序（契约 4.1）。
USAGE_ORDER: tuple[str, ...] = ("clone", "ultimate", "design_anchor", "script", "streaming")

#: 冻结的 status 四枚举（契约 3.1）。
STATUS_ENUM: tuple[str, ...] = ("usable", "missing_asset", "unsupported", "unknown")

_APP = "app/integrated_app"


def _ev(file: str, line: int, what: str, usage: str | None = None) -> dict[str, Any]:
    """构造一条 ``evidence`` 元素（契约 6.3）。"""
    item: dict[str, Any] = {"file": file, "line": line, "what": what}
    if usage:
        item["usage"] = usage
    return item


@dataclass(frozen=True)
class UsageRule:
    """单个「引擎 × 用法」的冻结判定规则。"""

    supported: bool
    ui: str = "none"
    tabs: tuple[str, ...] = ()
    route: str = ""
    consent: str = "none"
    needs_txt: bool = False
    #: 该用法经 ``load_persona_embedding`` 解析 persona（缺 .pt 且有 VoxCPM2 未就绪的运行时陷阱）。
    shared_cache: bool = False
    evidence: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class EngineRule:
    """单个主引擎的冻结规则集合。"""

    display_name: str
    usages: dict[str, UsageRule]
    note: str


# ---------------------------------------------------------------------------
# 冻结矩阵（契约 4.2 / 4.3 / 5.2）——能力表与 UI 表同源，避免两处漂移
# ---------------------------------------------------------------------------
ENGINE_RULES: dict[str, EngineRule] = {
    "voxcpm2": EngineRule(
        display_name="VoxCPM2",
        note=(
            "采样率以 config.yaml:42（48000）为准，spec.py:63 与之一致。"
            "OpenAI 兼容端点 /v1/audio/speech 会校验 persona/授权但未传 reference_audio_path"
            "（openai_api.py:1140-1148），不计入 clone（契约 P6）。"
        ),
        usages={
            "clone": UsageRule(
                supported=True,
                ui="select",
                tabs=("voice_clone",),
                route="/api/generate/voxcpm_clone",
                consent="switch",
                evidence=(
                    _ev(f"{_APP}/routes/generate/voxcpm2/clone.py", 176, "voxcpm_clone 收 persona_name 形参", "clone"),
                    _ev(
                        f"{_APP}/routes/generate/voxcpm2/clone.py",
                        255,
                        "persona_name 回退解析为参考 wav",
                        "clone",
                    ),
                ),
            ),
            "ultimate": UsageRule(
                supported=True,
                ui="select",
                tabs=("ultimate_clone",),
                route="/api/generate/voxcpm_ultimate",
                consent="switch",
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/voxcpm2/clone.py",
                        320,
                        "voxcpm_ultimate 收 persona_name 形参",
                        "ultimate",
                    ),
                    _ev(
                        f"{_APP}/routes/generate/voxcpm2/clone.py",
                        395,
                        "persona_name 回退解析为参考 wav",
                        "ultimate",
                    ),
                ),
            ),
            "design_anchor": UsageRule(
                supported=True,
                ui="select",
                tabs=("voice_design",),
                route="/api/generate/voxcpm_design",
                consent="not_checked",
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/voxcpm2/design.py",
                        92,
                        "voxcpm_design 收 persona_name 形参",
                        "design_anchor",
                    ),
                    _ev(
                        f"{_APP}/routes/generate/voxcpm2/design.py", 178, "设计页可选 persona 作为锚点", "design_anchor"
                    ),
                ),
            ),
            "script": UsageRule(
                supported=True,
                ui="datalist",
                tabs=("script",),
                route="/api/generate/voxcpm_script",
                consent="not_checked",
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/voxcpm2/script.py",
                        112,
                        "voxcpm_script 收 persona_names 形参",
                        "script",
                    ),
                    _ev(f"{_APP}/routes/generate/voxcpm2/script.py", 178, "persona_names 解析为角色映射", "script"),
                    _ev(
                        f"{_APP}/routes/generate/voxcpm2/script.py",
                        188,
                        "speaker_map 固定 engine=voxcpm2",
                        "script",
                    ),
                ),
            ),
            "streaming": UsageRule(
                supported=True,
                ui="select",
                tabs=("voice_clone", "voice_design"),
                route="/api/generate/streaming_sse",
                consent="audit_only",
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/voxcpm2/streaming.py",
                        523,
                        "streaming_sse 收 persona_name 形参",
                        "streaming",
                    ),
                    _ev(
                        f"{_APP}/routes/generate/voxcpm2/streaming.py",
                        596,
                        "SSE 路由统一 persona 加载",
                        "streaming",
                    ),
                ),
            ),
        },
    ),
    "indextts2": EngineRule(
        display_name="IndexTTS 2.5",
        note=(
            "克隆页已提供已保存音色下拉（indextts2_clone.html:25）；"
            "/api/generate/indextts2 收 persona_name 并在上传缺省时解析为参考音频（synthesize.py:192,342）。"
            "采样率以 config.yaml:54（22050）为准，spec.py:64 的 48000 为遗留值。"
        ),
        usages={
            "clone": UsageRule(
                supported=True,
                ui="select",
                tabs=("indextts2_clone",),
                route="/api/generate/indextts2",
                consent="switch",
                shared_cache=True,
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/indextts2/synthesize.py",
                        192,
                        "indextts2 收 persona_name 形参",
                        "clone",
                    ),
                    _ev(
                        f"{_APP}/routes/generate/indextts2/synthesize.py",
                        342,
                        "上传缺省时 persona_name 解析为参考 wav",
                        "clone",
                    ),
                    _ev(
                        f"{_APP}/templates/tabs/indextts2_clone.html",
                        25,
                        "克隆页提供已保存音色下拉",
                        "clone",
                    ),
                    _ev(
                        f"{_APP}/routes/generate/indextts2/synthesize.py",
                        506,
                        "使用解析后的参考音频调用 engine.infer 推理",
                        "clone",
                    ),
                ),
            ),
            "ultimate": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/engine_discovery.py",
                        43,
                        "能力探测：IndexTTS 无 generate_ultimate_clone，controllable=False",
                        "ultimate",
                    ),
                ),
            ),
            "design_anchor": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/engines/indextts2_engine.py",
                        1348,
                        "generate_voice_design 显式抛 NotImplementedError",
                        "design_anchor",
                    ),
                ),
            ),
            "script": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/engines/indextts2_engine.py",
                        1418,
                        "generate_script 显式抛 NotImplementedError",
                        "script",
                    ),
                ),
            ),
            "streaming": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/engines/indextts2_engine.py",
                        1439,
                        "generate_streaming 显式抛 NotImplementedError",
                        "streaming",
                    ),
                ),
            ),
        },
    ),
    "indextts20": EngineRule(
        display_name="IndexTTS 2.0",
        note=(
            "克隆页已提供已保存音色下拉（indextts20_clone.html:28），与 2.5 共用 "
            "/api/generate/indextts2（synthesize.py:192,342）并由 expected_engine 做版本闸门。"
            "采样率以 config.yaml:69（22050）为准，spec.py:65 的 48000 为遗留值。"
        ),
        usages={
            "clone": UsageRule(
                supported=True,
                ui="select",
                tabs=("indextts20_clone",),
                route="/api/generate/indextts2",
                consent="switch",
                shared_cache=True,
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/indextts2/synthesize.py",
                        192,
                        "indextts2 收 persona_name 形参",
                        "clone",
                    ),
                    _ev(
                        f"{_APP}/routes/generate/indextts2/synthesize.py",
                        342,
                        "上传缺省时 persona_name 解析为参考 wav",
                        "clone",
                    ),
                    _ev(
                        f"{_APP}/templates/tabs/indextts20_clone.html",
                        28,
                        "2.0 克隆页提供已保存音色下拉",
                        "clone",
                    ),
                    _ev(
                        f"{_APP}/routes/generate/indextts2/synthesize.py",
                        506,
                        "2.0/2.5 共用 engine.infer 推理路径",
                        "clone",
                    ),
                ),
            ),
            "ultimate": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/engine_discovery.py",
                        43,
                        "能力探测：IndexTTS 2.0 无 generate_ultimate_clone，controllable=False",
                        "ultimate",
                    ),
                ),
            ),
            "design_anchor": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/engines/indextts2_engine.py",
                        1348,
                        "generate_voice_design 显式抛 NotImplementedError",
                        "design_anchor",
                    ),
                ),
            ),
            "script": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/engines/indextts2_engine.py",
                        1418,
                        "generate_script 显式抛 NotImplementedError",
                        "script",
                    ),
                ),
            ),
            "streaming": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/engines/indextts2_engine.py",
                        1439,
                        "generate_streaming 显式抛 NotImplementedError",
                        "streaming",
                    ),
                ),
            ),
        },
    ),
    "breeze-tts2": EngineRule(
        display_name="Breeze TTS 2",
        note=(
            "引擎侧存在 generate_streaming（engines/breeze_tts2/engine.py:698），但无 HTTP 路由"
            "（routes/tabs.py:101-102 仅 design/clone/direction），按 HTTP 可达性记 unsupported（契约 P4）。"
        ),
        usages={
            "clone": UsageRule(
                supported=True,
                ui="select",
                tabs=("breeze_clone",),
                route="/api/generate/breeze_clone",
                consent="switch",
                needs_txt=True,
                shared_cache=True,
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/breeze_tts2/clone.py", 32, "breeze_clone 收 persona_name 形参", "clone"
                    ),
                    _ev(
                        f"{_APP}/templates/tabs/breeze_clone.html",
                        22,
                        "克隆页提供已保存音色下拉",
                        "clone",
                    ),
                    _ev(
                        f"{_APP}/routes/generate/breeze_tts2/_ref.py",
                        69,
                        "persona 转写缺失时返回 400",
                        "clone",
                    ),
                    _ev(
                        f"{_APP}/engines/breeze_tts2/engine.py",
                        451,
                        "引擎侧硬校验：有参考音频就必须有转写",
                        "clone",
                    ),
                ),
            ),
            "ultimate": UsageRule(
                supported=True,
                ui="select",
                tabs=("breeze_direction",),
                route="/api/generate/breeze_direction",
                consent="switch",
                needs_txt=True,
                shared_cache=True,
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/breeze_tts2/direction.py",
                        33,
                        "breeze_direction 收 persona_name 形参",
                        "ultimate",
                    ),
                    _ev(
                        f"{_APP}/templates/tabs/breeze_direction.html",
                        21,
                        "导演页提供已保存音色下拉",
                        "ultimate",
                    ),
                    _ev(
                        f"{_APP}/routes/generate/breeze_tts2/direction.py",
                        102,
                        "映射到 generate_ultimate_clone",
                        "ultimate",
                    ),
                    _ev(
                        f"{_APP}/engines/breeze_tts2/engine.py",
                        664,
                        "Voice Direction 强制 ref_text",
                        "ultimate",
                    ),
                ),
            ),
            "design_anchor": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/routes/generate/breeze_tts2/design.py",
                        25,
                        "breeze_design 形参无 persona_name",
                        "design_anchor",
                    ),
                ),
            ),
            "script": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/routes/tabs.py",
                        101,
                        "Breeze 专属 tab 仅 design/clone/direction，无 script 路由",
                        "script",
                    ),
                ),
            ),
            "streaming": UsageRule(
                supported=False,
                evidence=(
                    _ev(
                        f"{_APP}/engines/breeze_tts2/engine.py",
                        698,
                        "引擎侧有 generate_streaming，但无任何 HTTP 路由（按 HTTP 可达性记 unsupported）",
                        "streaming",
                    ),
                    _ev(
                        f"{_APP}/routes/tabs.py",
                        101,
                        "Breeze 专属 tab 仅 design/clone/direction，无 streaming 路由",
                        "streaming",
                    ),
                ),
            ),
        },
    ),
}


def _excluded_entities() -> list[dict[str, Any]]:
    """契约 12：范围外实体（固定 4 条，与音色无关）。"""
    return [
        {
            "name": "voicebox",
            "kind": "辅助引擎",
            "reason": "音频→音频音色转换，不实现 TTSEngine（文本→语音），无「音色 × 文本生成」适配面",
            "evidence": [
                _ev(f"{_APP}/engine_interface.py", 948, "Voicebox 注册为语音转换引擎（音频→音频）"),
                _ev(f"{_APP}/routes/generate/voicebox/convert.py", 6, "Voicebox 路由：音频→音频音色转换，不收文本"),
            ],
        },
        {
            "name": "step-audio-editx",
            "kind": "辅助引擎",
            "reason": "音频编辑（参考音频 + 编辑指令 → 编辑音频），不做文本→语音；路由不收 persona_name",
            "evidence": [
                _ev(f"{_APP}/engine_interface.py", 964, "Step-Audio-EditX 注册为音频编辑引擎"),
                _ev(
                    f"{_APP}/routes/generate/step_audio_editx/edit.py",
                    4,
                    "编辑路由：参考音频 + 编辑指令 → 编辑音频",
                ),
            ],
        },
        {
            "name": "SenseVoiceSmall",
            "kind": "辅助小模型",
            "reason": "ASR（语音识别），用于转写/参考文本，无音色生成能力",
            "evidence": [
                _ev("config.yaml", 27, "asr_path 指向 SenseVoiceSmall 转写模型"),
                _ev(f"{_APP}/config.py", 114, "VOXCPM2_ASR_PATH：ASR 辅助模型，不参与 TTS 生成"),
            ],
        },
        {
            "name": "speech_zipenhancer",
            "kind": "辅助小模型",
            "reason": "降噪/语音增强，无音色生成能力",
            "evidence": [
                _ev("config.yaml", 28, "denoiser_path 指向 speech_zipenhancer 降噪模型"),
                _ev(f"{_APP}/config.py", 115, "VOXCPM2_DENOISER_PATH：降噪辅助模型，不参与 TTS 生成"),
            ],
        },
    ]


def _clone_unverified_allow() -> bool:
    """读取 ``security.clone_unverified_allow``（默认 True，见 config_models.py:644-651）。"""
    try:
        return bool(get_config().pydantic_config.security.clone_unverified_allow)
    except Exception:  # noqa: BLE001 - 配置不可用时与 Pydantic 默认值保持一致
        return True


def _now_iso() -> str:
    """响应生成时刻：ISO 8601 含本地时区偏移，秒级。"""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _route_paths(app_routes: Iterable[Any] | None) -> set[str] | None:
    """把 FastAPI 路由表压成路径集合；None 表示调用方不做路由漂移检测。

    FastAPI 0.141 / Starlette 1.3 起 ``include_router`` 生成的是惰性
    ``_IncludedRouter``，``app.routes`` 顶层拿不到真实 path；这里同时读取
    ``effective_route_contexts()`` 展开后的 path，避免把整张矩阵误判为 unknown。
    """
    if app_routes is None:
        return None
    paths: set[str] = set()

    def _walk(routes: Iterable[Any]) -> None:
        for route in routes:
            path = getattr(route, "path", None)
            if isinstance(path, str) and path:
                paths.add(path)
            effective = getattr(route, "effective_route_contexts", None)
            if callable(effective):
                for context in effective():
                    context_path = getattr(context, "path", "")
                    if isinstance(context_path, str) and context_path:
                        paths.add(context_path)
            children = getattr(route, "routes", None)
            if isinstance(children, (list, tuple)):
                _walk(children)

    _walk(app_routes)
    return paths


def _engine_languages(engine: str) -> list[str]:
    """语言列表唯一读取口径：``get_metadata()``（权威 = config.yaml）。"""
    meta = engine_registry.get_metadata(engine)
    raw = meta.get("languages")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw]


def aggregate_status(usage_states: Iterable[str]) -> str:
    """按契约 3.3 聚合 5 个单用法状态为引擎级唯一 status。

    优先级：``usable`` > ``missing_asset`` > ``unknown`` > ``unsupported``。
    必须逐 usage 判定后再调用本函数，不允许对引擎直接写死结论。
    """
    states = list(usage_states)
    if any(state == "usable" for state in states):
        return "usable"
    if any(state == "missing_asset" for state in states):
        return "missing_asset"
    if any(state == "unknown" for state in states):
        return "unknown"
    return "unsupported"


def _engine_consent_warnings(
    usage: str,
    rule: UsageRule,
    profile: VoiceProfile,
    clone_allow: bool,
) -> list[dict[str, Any]]:
    """按 usage 粒度生成 consent 类 warning（契约 7.1，只写 warnings、不改 status）。"""
    warnings: list[dict[str, Any]] = []
    if rule.consent == "switch" and profile.consent_state == "unverified":
        warnings.append(
            {
                "code": "consent_unverified",
                "message": (
                    f"音色未声明授权（unverified）：{usage} 放行但审计"
                    f"（security.clone_unverified_allow={str(clone_allow).lower()}）"
                ),
                "usage": usage,
            }
        )
        if not clone_allow:
            warnings.append(
                {
                    "code": "consent_would_be_rejected",
                    "message": (
                        f"音色未声明授权（unverified）且 security.clone_unverified_allow=false："
                        f"{usage} 会被 400 拒绝（不改变 status）"
                    ),
                    "usage": usage,
                }
            )
    elif rule.consent == "audit_only":
        warnings.append(
            {
                "code": "consent_audit_only",
                "message": f"{usage} 仅审计授权状态，不受 clone_unverified_allow 约束",
                "usage": usage,
            }
        )
    elif rule.consent == "not_checked":
        warnings.append(
            {
                "code": "consent_not_checked",
                "message": f"{usage} 路由不做任何 consent 检查",
                "usage": usage,
            }
        )
    return warnings


def _derived_cache_warning(usage: str, profile: VoiceProfile) -> dict[str, Any] | None:
    """``{name}.pt`` 缺失且 VoxCPM2 未加载时的运行时陷阱（契约 P3 / 6.2）。"""
    root = os.path.dirname(profile.reference_wav)
    pt_path = os.path.join(root, f"{profile.name}.pt")
    if os.path.exists(pt_path) or registry.is_voxcpm_ready():
        return None
    return {
        "code": "derived_cache_missing",
        "message": (
            f"无 {profile.name}.pt 且 VoxCPM2 未加载：首个 {usage} 请求会以 400 "
            "EngineNotLoadedError 失败（不改变 status）"
        ),
        "usage": usage,
    }


def _judge_engine(
    engine: str,
    rule: EngineRule,
    profile: VoiceProfile,
    clone_allow: bool,
    app_paths: set[str] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """判定单个引擎，返回 ``(engines[] 元素, unknowns[] 片段)``。"""
    meta = engine_registry.get_metadata(engine)
    registered = engine_registry.is_registered(engine)
    languages = _engine_languages(engine) if registered else []
    current_engine = registry.current_engine
    unknowns: list[dict[str, Any]] = []
    engine_warnings: list[dict[str, Any]] = []

    if registered and current_engine != engine:
        engine_warnings.append(
            {
                "code": "engine_inactive",
                "message": (
                    f"当前激活引擎为 {current_engine or '(未加载)'}；"
                    f"该条目需 current_engine == {engine} 才可达（不改变 status）"
                ),
            }
        )

    if registered and not languages:
        unknowns.append(
            {
                "engine": engine,
                "usage": "",
                "reason": "get_metadata() 未返回 languages（config 不可用），language 判定退化为 unknown",
                "verify": (
                    '运行 python -c "from integrated_app.model_registry import '
                    'load_engine_specs_from_config as f; f()" 后重查，或查看启动日志 '
                    "[ModelRegistry] 已从配置加载 N 个引擎规格"
                ),
            }
        )
    elif registered and profile.language not in languages:
        engine_warnings.append(
            {
                "code": "language_unsupported",
                "message": (
                    f"音色语言 {profile.language} 不在 {engine} 支持列表 {languages} 中；"
                    "运行时仅告警不回退，不改变 status"
                ),
            }
        )

    if not registered:
        unknowns.append(
            {
                "engine": engine,
                "usage": "",
                "reason": "engine_registry.is_registered(engine) == False",
                "verify": "查 /api/engines/list；若 hidden_engines 命中，改查 commercial_mode 开关",
            }
        )
        return (
            {
                "engine": engine,
                "display_name": rule.display_name,
                "status": "unknown",
                "usages": [],
                "ui_entry": {},
                "ui_tabs": [],
                "missing": [],
                "warnings": engine_warnings,
                "evidence": [
                    _ev(
                        f"{_APP}/engine_interface.py",
                        837,
                        "engine_registry.is_registered() 返回 False，无法静态判定",
                    )
                ],
                "note": rule.note,
            },
            unknowns,
        )

    # 1) 逐 usage 判定（unsupported > missing_asset > usable，契约 3.2）
    states: dict[str, str] = {}
    for usage in USAGE_ORDER:
        usage_rule = rule.usages[usage]
        if not usage_rule.supported:
            states[usage] = "unsupported"
            continue
        if app_paths is not None and usage_rule.route and usage_rule.route not in app_paths:
            states[usage] = "unknown"
            unknowns.append(
                {
                    "engine": engine,
                    "usage": usage,
                    "reason": f"冻结路由 {usage_rule.route} 未在 app.routes 中注册（契约漂移）",
                    "verify": (
                        'python -c "from integrated_app.app_server import create_app; '
                        'print([r.path for r in create_app().routes])"，比对契约 4.3'
                    ),
                }
            )
            continue
        if usage_rule.needs_txt and not profile.reference_text:
            states[usage] = "missing_asset"
            continue
        states[usage] = "usable"

    # 2) 聚合 status（契约 3.3：先逐 usage，再聚合）
    usable = [usage for usage in USAGE_ORDER if states[usage] == "usable"]
    status = aggregate_status(states[usage] for usage in USAGE_ORDER)

    missing = ["txt"] if status == "missing_asset" else []

    # 3) usage 级 warnings（consent / ref_text / 派生缓存），只写 warnings、不改 status
    usage_warnings: list[dict[str, Any]] = []
    for usage in USAGE_ORDER:
        usage_rule = rule.usages[usage]
        if states[usage] not in ("usable", "missing_asset"):
            continue
        usage_warnings.extend(_engine_consent_warnings(usage, usage_rule, profile, clone_allow))
        if usage_rule.needs_txt and not profile.reference_text:
            usage_warnings.append(
                {
                    "code": "ref_text_required",
                    "message": (
                        f"{usage} 必须提供参考音频的准确转写：persona 缺 .txt 时该用法返回 400"
                        "（不改变 status，status 已由 missing_asset 表达）"
                    ),
                    "usage": usage,
                }
            )
        # voxcpm2 自身用法不需要该警告：VoxCPM2 未就绪时请求会先被引擎就绪门禁拦下
        # （voxcpm2/clone.py:pre_validate），与「其它引擎可运行但共享 .pt 缺失」不同。
        if usage_rule.shared_cache and engine != "voxcpm2":
            derived = _derived_cache_warning(usage, profile)
            if derived is not None:
                usage_warnings.append(derived)

    # 4) UI 入口（契约 5）：只对真正可用的 usage 暴露
    ui_entry: dict[str, str] = {}
    tabs: set[str] = set()
    for usage in usable:
        usage_rule = rule.usages[usage]
        ui_entry[usage] = usage_rule.ui
        if usage_rule.ui != "none":
            tabs.update(usage_rule.tabs)

    evidence = [item for usage in USAGE_ORDER for item in rule.usages[usage].evidence]
    if not evidence:
        evidence = [_ev(f"{_APP}/engine_interface.py", 803, "get_metadata() 提供该引擎注册元数据")]

    note = rule.note
    if status == "missing_asset":
        note = f"{note} 缺 .txt：clone/ultimate 的 persona-only 路径会以 400 失败（_ref.py:69-78）。"

    engine_entry: dict[str, Any] = {
        "engine": engine,
        "display_name": str(meta.get("display_name") or rule.display_name),
        "status": status,
        "usages": usable,
        "ui_entry": ui_entry,
        "ui_tabs": sorted(tabs),
        "missing": missing,
        "warnings": engine_warnings + usage_warnings,
        "evidence": evidence,
        "note": note,
    }
    return engine_entry, unknowns


def build_engine_matrix(
    profile: VoiceProfile,
    *,
    app_routes: Iterable[Any] | None = None,
) -> dict[str, Any]:
    """组装 ``GET /api/persona/{name}/engine-matrix`` 的 200 响应体。

    Args:
        profile: 已由 ``load_voice_profile`` 解析的只读音色画像。
        app_routes: FastAPI 路由表（``request.app.routes``），用于契约漂移检测；
            None 表示跳过该检测（单测可直接调用）。

    Returns:
        dict: 契约 2.1 的 5 字段响应（name / fingerprint / generated_at / engines / summary）。
    """
    clone_allow = _clone_unverified_allow()
    app_paths = _route_paths(app_routes)

    engines: list[dict[str, Any]] = []
    unknowns: list[dict[str, Any]] = []
    for engine in ENGINE_ORDER:
        engine_entry, engine_unknowns = _judge_engine(
            engine,
            ENGINE_RULES[engine],
            profile,
            clone_allow,
            app_paths,
        )
        engines.append(engine_entry)
        unknowns.extend(engine_unknowns)

    status_counts = {status: sum(1 for item in engines if item["status"] == status) for status in STATUS_ENUM}
    ui_ready = sorted(item["engine"] for item in engines if item["ui_tabs"])
    api_only = sorted(item["engine"] for item in engines if item["usages"] and not item["ui_tabs"])

    fingerprint = profile.fingerprint or compute_voice_fingerprint(profile.reference_wav)

    return {
        "name": profile.name,
        "fingerprint": fingerprint,
        "generated_at": _now_iso(),
        "engines": engines,
        "summary": {
            "engines_total": len(ENGINE_ORDER),
            "status_counts": status_counts,
            "ui_ready_engines": ui_ready,
            "api_only_engines": api_only,
            "warning_count": sum(len(item["warnings"]) for item in engines),
            "policy": {
                "clone_unverified_allow": clone_allow,
                "current_engine": registry.current_engine,
                "voxcpm2_ready": registry.is_voxcpm_ready(),
            },
            "excluded": _excluded_entities(),
            "unknowns": unknowns,
        },
    }
