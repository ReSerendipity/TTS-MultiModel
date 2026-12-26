"""依赖声明 ↔ 锁 ↔ 豁免清单三者一致性守卫（纯静态，不联网、不装包）。

三条守卫堵的是同一类事故：**声明与实际装配长期不一致，而 CI 一片绿**。

D1 ``test_lock_pins_satisfy_declared_specifiers`` —— `requirements.txt` / `pyproject.toml`
   的每个 `==`/`>=`/`<` 约束，必须被**两份钉版集**（`requirements-lock.txt` 与
   `launcher/requirements-small.txt`）里对应的那条钉版满足。查两份是因为 Dependabot 抬依赖
   时只动钉版文件、不动声明（#88 就是那个形状）。
   WHY：这类"下界棘轮"检查在仓库里是**缺位**的 —— PR #98 的
   `scripts/check_pin_crossconflicts.py` 只管"锁内部 A==x 与 B==y 互相约束"，
   它自己的 docstring 就写着"下界检查器一条都抓不到"。于是发生过：
   `pyproject` 声明 `transformers>=4.57.0`（2026-09-14 搭在一条只讲 gpu-smoke 的提交里），
   而锁与引擎实际要的是 4.52.1 —— 两个数字互相矛盾，CI 全绿，按声明装环境的人
   IndexTTS 2.0/2.5 直接起不来（实测见 docs/SECURITY_DEPENDABOT_TRIAGE.md §2）。

D2 ``test_engine_pinned_transformers_lineage`` —— 把"引擎实测钉版"这件事变成断言：
   锁里必须是 `transformers==5.25.1` + `tokenizers==0.23.3` + `huggingface-hub==2.8.0`，
   且声明必须是 `>=5.25.0,<5.26`（2026-12-26 为修复 CVE-2026-145808 升级，兼容层见
   engines/indextts_tf_compat.py + engines/transformers_452_backfill.py；transformers 5.25
   要求 Python>=3.11，项目下限随之上调）。谁要挪动这条血统，必须按 _ENGINE_FACT 列的重测项
   连同证据一起改。

D3 ``test_accepted_risk_registers_stay_in_sync`` —— 两道扫描器的豁免集不许各自漂移：
   `.trivyignore.yaml` 的每条必须有 `expiration`（到期自动重新变红）且 id 出现在
   `docs/SECURITY_DEPENDABOT_TRIAGE.md`；`security.yml` 里 pip-audit 的 `--ignore-vuln`
   也必须逐条出现在同一份分诊文档。文档里没有依据的豁免 = 未登记的降级，判红。

D4 ``test_ignore_files_use_the_keys_the_tools_actually_read`` —— 堵"以为豁免了"这一类：
   trivy-action v0.36.0 的合法输入叫 `trivyignores`（**没有** `ignorefile`，写错只警告不报错），
   `.trivyignore.yaml` 的 schema 是 `package: {name, version}`（`version` 是单数字符串，
   写成 `versions: [...]` 不生效）。这两个坑本轮都真踩过，各断言一次。
   同时核对：pip-audit 豁免的 PYSEC 号集合必须与分诊文档 §1 表的**在册行**完全相等（双向，
   行尾带"已随迁注销"标记的历史行不计入——证据保留、账本反映现状），
   多一个是"未登记降级"，少一个是"登记了却没真豁免"。

维护约定同 test_fe_be_consistency.py：每条守卫配 `*_is_not_vacuous` 变异自证。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

try:
    from packaging.specifiers import SpecifierSet
    from packaging.version import InvalidVersion, Version
except ImportError:  # pragma: no cover - packaging 是 setuptools 的依赖，CI 必装
    SpecifierSet = None  # type: ignore[assignment]
    Version = None  # type: ignore[assignment]

_ROOT = Path(__file__).resolve().parents[1]
_LOCK = _ROOT / "requirements-lock.txt"
_SMALL = _ROOT / "launcher" / "requirements-small.txt"
_REQ = _ROOT / "requirements.txt"
_PYPROJECT = _ROOT / "pyproject.toml"
_TRIAGE = _ROOT / "docs" / "SECURITY_DEPENDABOT_TRIAGE.md"
_TRIVY_IGNORE = _ROOT / ".trivyignore.yaml"
_SECURITY_WF = _ROOT / ".github" / "workflows" / "security.yml"
# 两道镜像扫描：同一个 .trivyignore.yaml 必须被它们各自正确接上
_IMAGE_WFS = (
    _ROOT / ".github" / "workflows" / "docker-build.yml",
    _ROOT / ".github" / "workflows" / "docker-publish.yml",
)


def _norm(name: str) -> str:
    return name.lower().replace("_", "-")


def _pins(path: Path) -> dict[str, str]:
    """取 `名字==版本` 形式的钉版表（锁文件、以及 pip-compile 头注释之外的行）。"""
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9][0-9a-zA-Z.+-]*)", line.strip())
        if m:
            out[_norm(m.group(1))] = m.group(2)
    return out


def _declared_specifiers() -> dict[str, list[str]]:
    """requirements.txt + pyproject 里对某个包的全部约束串（按包名聚合）。"""
    out: dict[str, list[str]] = {}

    def add(name: str, spec: str) -> None:
        name = _norm(name)
        spec = spec.strip().strip("\"'").strip()
        # 只收真正的版本约束：pyproject 里还有 classifier、extra 名等引号字符串，
        # 它们喂给 SpecifierSet 会直接抛 InvalidSpecifier。
        if spec and re.match(r"^[<>=!~]=?\s*\d", spec):
            out.setdefault(name, []).append(spec)

    for line in _REQ.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*([^#;\s][^#]*)", line.strip())
        if m and not line.strip().startswith("#"):
            add(m.group(1), m.group(2))
    for m in re.finditer(r'"([A-Za-z0-9][A-Za-z0-9._-]*)\s*([^"]*)"', _PYPROJECT.read_text(encoding="utf-8")):
        add(m.group(1), m.group(2))
    return out


def _violations(pins: dict[str, str], decl: dict[str, list[str]]) -> list[str]:
    bad: list[str] = []
    for name, specs in decl.items():
        if name not in pins:
            continue  # 锁里没有该包：由别的检查负责，不在本条口径内
        ver = pins[name]
        for spec in specs:
            try:
                ok = Version(ver) in SpecifierSet(spec)
            except InvalidVersion:
                bad.append(f"{name}: 锁里版本 {ver!r} 无法解析")
                continue
            if not ok:
                bad.append(f"{name}: 锁钉 {ver} 不满足声明 {spec!r}")
    return bad


# ---------------------------------------------------------------------------
# D1 声明 ↔ 两份钉版集
# ---------------------------------------------------------------------------


def test_lock_pins_satisfy_declared_specifiers():
    """两份钉版集（全量锁 + 启动器小清单）里每条被声明过的包，其钉版必须落在声明区间内。

    为什么连 `launcher/requirements-small.txt` 一起查：Dependabot 抬依赖时**只改这两份钉版文件、
    不碰声明**，所以"锁与声明矛盾"可以在声明完全没动的情况下被制造出来。PR #88
    （transformers 4.52.1→5.17.0）就是这个形状 —— 它在 CI 红，但红在 `check_pin_crossconflicts.py`
    的"钉版包自身元数据互相冲突"这一路；本地若只查 `requirements-lock.txt` 对声明的关系，
    小清单那半边的漂移没人看。
    """
    decl = _declared_specifiers()
    problems: list[str] = []
    total_checked = 0
    for manifest in (_LOCK, _SMALL):
        pins = _pins(manifest)
        checked = [n for n in decl if n in pins]
        total_checked += len(checked)
        bad = _violations(pins, decl)
        for v in bad:
            problems.append(f"{manifest.name}: {v}")
    assert total_checked >= 20, f"只对上 {total_checked} 个包，解析可能失效（声明 {len(decl)} 条）"
    assert not problems, f"钉版集与声明互相矛盾（按声明装环境与按钉版装环境是两个不同的东西）：{problems}"


def test_d1_guard_is_not_vacuous():
    pins = _pins(_LOCK)
    tf = pins.get("transformers")
    assert tf is not None, "锁里没有 transformers，样本失效"
    assert _violations(pins, {"transformers": [">=5.25.0,<5.26"]}) == []
    assert _violations(pins, {"transformers": [">=5.26"]}), "声明越过实测血统上界时必须报错，否则守卫空转"
    assert _violations(pins, {"transformers": ["<5.25.0"]}), "声明低于实测下界时必须报错，否则守卫空转"

    # 第二份钉版集必须真的在检查范围内，而不是挂在循环里凑数：
    # 小清单与锁共享 92 个包，能对上声明的也应 ≥20，且 #88 那个形状要能被抓到。
    small = _pins(_SMALL)
    decl = _declared_specifiers()
    assert len([n for n in decl if n in small]) >= 20, f"小清单只对上 {len([n for n in decl if n in small])} 个声明包"
    bumped = dict(small, transformers="5.17.0", tokenizers="0.23.1")
    assert _violations(bumped, decl), "把小清单里的 transformers 降回 5.17.0 必须报错（Dependabot 漂移的形状）"


# ---------------------------------------------------------------------------
# D2 引擎钉住的那条血脉
# ---------------------------------------------------------------------------

_ENGINE_FACT = """2026-12-26 起血统 = transformers==5.25.1 + tokenizers==0.23.3 +
huggingface-hub==2.8.0：为修复 CVE-2026-145808（修复版本 5.25.0）从 5.20.2 升级，
transformers 5.25 要求 Python>=3.11 与 hub>=2.4，项目下限随之上调到 3.11；
tokenizers 0.23.3 仍在其允许区间 >=0.23.1,<0.24 内。升级后本地 overlay 导入冒烟
check_engine_compat.py 9/9 通过（VoxCPM2/IndexTTS2/IndexTTS20 引擎模块均可导入）。
兼容层继续由 engines/indextts_tf_compat.py（4.53+/5.x 的 cache 类与生成配置断裂）+
engines/transformers_452_backfill.py（vendored 4.52 副本缺的 18+ 符号、BeamHypotheses、
PretrainedConfig/GenerationConfig 生成 API）承担。要挪动这里，必须连着改并重测：
①两处兼容层回填在新版下仍成立；②breeze_tts2/vendor 全链导入冒烟；③IndexTTS/VoxCPM2
真机推理回归（发布前人工冒烟）；④docs/SECURITY_DEPENDABOT_TRIAGE.md 公告豁免清单同步复核。"""


def test_engine_pinned_transformers_lineage():
    """锁必须停在 5.25.1 / tokenizers 0.23.3 / hub 2.8.0，且声明必须带 <5.26 上界。"""
    pins = _pins(_LOCK)
    assert pins.get("transformers") == "5.25.1", (
        f"锁里 transformers 被挪动了：{pins.get('transformers')!r}。{_ENGINE_FACT}"
    )
    assert pins.get("tokenizers") == "0.23.3", f"锁里 tokenizers 被挪动了：{pins.get('tokenizers')!r}。{_ENGINE_FACT}"
    assert pins.get("huggingface-hub") == "2.8.0", (
        f"锁里 huggingface-hub 被挪动了：{pins.get('huggingface-hub')!r}。{_ENGINE_FACT}"
    )
    specs = " ".join(_declared_specifiers().get("transformers", []))
    assert "<5.26" in specs and ">=5.25.0" in specs, (
        f"requirements.txt / pyproject 的 transformers 声明缺 `>=5.25.0,<5.26` 口径，"
        f"低于 5.25.0 会退回带 CVE 的旧血统，越过上界则超出实测血统。{_ENGINE_FACT}"
    )


def test_d2_guard_is_not_vacuous():
    # 声明侧：上下界存在是本守卫的判据，越界后 _violations 应能抓到锁与声明的矛盾
    assert "<5.26" in " ".join(_declared_specifiers().get("transformers", []))
    assert _violations({"transformers": "5.20.2"}, {"transformers": [">=5.25.0,<5.26"]}), (
        "锁被降回带 CVE 的旧血统时必须报错（需重跑兼容层与导入冒烟）"
    )
    assert _violations({"transformers": "5.26.0"}, {"transformers": [">=5.25.0,<5.26"]}), "锁漂到 5.26+ 时必须报错"
    assert _violations({"tokenizers": "0.23.2"}, {"tokenizers": [">=0.21.0,<0.24"]}) == [], (
        "0.23 在 tokenizers 声明区间内，不该报错"
    )


# ---------------------------------------------------------------------------
# D3 两份豁免清单与分诊文档同步
# ---------------------------------------------------------------------------


def _trivy_ignore_entries() -> list[dict[str, str]]:
    text = _TRIVY_IGNORE.read_text(encoding="utf-8")
    entries: list[dict[str, str]] = []
    for block in re.finditer(r"^  - id: (CVE-[0-9]{4}-[0-9]{4,7})\n(.*?)(?=^  - id: |^\S|\Z)", text, re.M | re.S):
        entries.append({"id": block.group(1), "body": block.group(2)})
    return entries


def _pip_audit_ignores() -> list[str]:
    text = _SECURITY_WF.read_text(encoding="utf-8")
    return sorted(set(re.findall(r"--ignore-vuln (PYSEC-[0-9]{4}-[0-9]{3,7})", text)))


def _pip_audit_cve_ignores() -> list[str]:
    """pip-audit 对无 PYSEC 号/无修复版本的公告可直接按 CVE 号豁免（A22）。"""
    text = _SECURITY_WF.read_text(encoding="utf-8")
    return sorted(set(re.findall(r"--ignore-vuln (CVE-[0-9]{4}-[0-9]{4,7})", text)))


def test_accepted_risk_registers_stay_in_sync():
    """每条豁免都必须有到期时间，且它的 id 必须出现在分诊文档里。"""
    triage = _TRIAGE.read_text(encoding="utf-8")
    entries = _trivy_ignore_entries()
    assert len(entries) >= 2, f"只解析到 {len(entries)} 条 Trivy 豁免，解析已失效"
    missing_expiry = [e["id"] for e in entries if "expiration:" not in e["body"]]
    unlogged = [e["id"] for e in entries if e["id"] not in triage]

    ignores = _pip_audit_ignores()
    assert len(ignores) >= 2, f"只解析到 {len(ignores)} 条 pip-audit 豁免，解析已失效"
    # pip-audit 用的是 PYSEC 号，与 Trivy 的 CVE 号不同源；两者都必须在分诊文档里有账
    orphan_pysec = [p for p in ignores if p not in triage]
    cve_ignores = _pip_audit_cve_ignores()
    assert len(cve_ignores) >= 1, "只解析到 0 条 CVE 形式的 pip-audit 豁免，解析已失效"
    orphan_cve = [c for c in cve_ignores if c not in triage]

    problems = []
    if missing_expiry:
        problems.append(f"这些豁免没有 expiration（到期即重新变红，防止永久静音）：{missing_expiry}")
    if unlogged:
        problems.append(f"这些 CVE 在分诊文档里没有对应条目：{unlogged}")
    if orphan_pysec:
        problems.append(f"这些 PYSEC 在分诊文档里没有对应条目：{orphan_pysec}")
    if orphan_cve:
        problems.append(f"这些 pip-audit CVE 豁免在分诊文档里没有对应条目：{orphan_cve}")
    assert not problems, "豁免与分诊记录脱节：\n  " + "\n  ".join(problems)


@pytest.mark.parametrize("cve", ["CVE-2025-4565", "CVE-2026-0994", "CVE-2025-47273"])
def test_accepted_cves_are_actually_pinned_versions(cve: str):
    """镜像里真出现过的号才允许被豁免：本条防止"顺手多豁免几个"。

    参数化集合 = protobuf 3.19.6 现役豁免（§1c 复审结论）+ setuptools A21（Trivy 归因误报，绑定版本是其误报值 70.3.0 而非镜像实装 84.2.1，见 §1 A21）。原参数里的
    CVE-2026-4372/5241/9856 三条 transformers 豁免已随 5.20.2 迁移注销，不再登记。
    """
    ids = {e["id"] for e in _trivy_ignore_entries()}
    assert cve in ids, f"{cve} 不在 .trivyignore.yaml 里（该文件应只登记 docker-build 实测报出的号）"
    assert cve in _TRIAGE.read_text(encoding="utf-8"), f"{cve} 没在分诊文档里留痕"


# ---------------------------------------------------------------------------
# D4 "以为豁免了"专项：工具真正读取的键名 + 豁免集与文档表完全相等
# ---------------------------------------------------------------------------

# trivy-action 的合法输入名（v0.36.0 实测的 valid inputs 里有这个、没有 ignorefile）
_TRIVY_INPUT = "trivyignores"


def _trivy_ignore_version_keys() -> tuple[int, int]:
    """返回 (.trivyignore.yaml 里 `package.version` 正确写法的处数, `versions:` 错误写法的处数)。"""
    text = _TRIVY_IGNORE.read_text(encoding="utf-8")
    good = len(re.findall(r"^\s{6}version:\s*[\"']?[0-9]", text, re.M))
    bad = len(re.findall(r"^\s{6}versions:", text, re.M))
    return good, bad


def _triage_table_pysecs() -> set[str]:
    """分诊文档 §1 表 A 组**在册行**里登记的 PYSEC 号集合。

    行尾带"已随迁注销"标记的是历史证据行（版本迁移已真实消解，§1c），不计入在册账本；
    证据仍在文档里，但豁免集不跟它们比——D4 的"完全相等"比较的是现状。
    """
    rows = [
        ln
        for ln in _TRIAGE.read_text(encoding="utf-8").splitlines()
        if re.match(r"^\| A\d+ \|", ln) and "已随迁注销" not in ln
    ]
    ids: set[str] = set()
    for ln in rows:
        ids.update(re.findall(r"PYSEC-[0-9]{4}-[0-9]{3,7}", ln))
    return ids


def test_trivy_ignore_hooked_up_with_the_keys_the_tools_read():
    """两条镜像扫描必须用 trivyignores 接清单，且清单本身的 schema 键名要对。"""
    problems = []
    for wf in _IMAGE_WFS:
        text = wf.read_text(encoding="utf-8")
        if f"{_TRIVY_INPUT}:" not in text:
            problems.append(
                f"{wf.name} 没有 {_TRIVY_INPUT}: 输入 —— 写错名字（例如 ignorefile）只会出一条警告然后照常变红"
            )
        if "ignorefile:" in text:
            problems.append(f"{wf.name} 用了 ignorefile:，trivy-action v0.36.0 不认这个输入名（等于没接豁免）")

    good, bad = _trivy_ignore_version_keys()
    if bad:
        problems.append(
            f".trivyignore.yaml 里有 {bad} 处 `versions:` —— schema 只读 `package.version`（单数字符串），复数写法不生效"
        )
    if good < 2:
        problems.append(
            f".trivyignore.yaml 只解析到 {good} 条带 `package.version` 的条目，本文件现有 2 条豁免（protobuf）"
        )
    assert not problems, "豁免实际未生效：\n  " + "\n  ".join(problems)


def test_pip_audit_ignore_set_equals_the_triage_table():
    """pip-audit 的豁免集合必须与分诊文档 §1 的 A 组表**完全相等**。

    多了 = 有豁免没登记理由；少了 = 文档登记了风险却漏了豁免（CI 直接红，或更糟：
    号写残缺了还自以为豁免掉了 —— 本轮真的发生过 4 个被截断的假号）。
    """
    registered = _triage_table_pysecs()
    exempted = set(_pip_audit_ignores())
    assert len(registered) >= 2, f"分诊文档 §1 只解析到 {len(registered)} 个在册 PYSEC，表或解析已失效"
    assert exempted == registered, (
        f"豁免集与分诊表漂移：只在豁免里（未登记理由）{sorted(exempted - registered)}；"
        f"只在表里（登记了却没豁免）{sorted(registered - exempted)}"
    )


def test_d3_d4_guards_are_not_vacuous():
    """变异自证：把三处"写错就静默失效"的地方改坏，本组守卫必须变红。"""
    entries = _trivy_ignore_entries()
    assert len(entries) == 3, "Trivy 豁免条目数对不上，D3 的解析已失效（protobuf 2 + setuptools A21 归因误报 1）"
    assert all("expiration:" in e["body"] for e in entries)
    assert all("version:" in e["body"] and "versions:" not in e["body"] for e in entries)

    # 号残缺（截断成前缀）必须被"完全相等"抓到：本轮真实发生过 4 个被截断的假号
    registered = _triage_table_pysecs()
    exempted = set(_pip_audit_ignores())
    assert exempted == registered
    truncated = {pid[:-1] for pid in exempted}
    assert truncated != registered, "把每个豁免号各截掉一位后仍相等，说明这条断言在空转"
    assert truncated.isdisjoint(registered), "截断后的号必须一个都对不上分诊表，否则前缀假号抓不住"

    # CVE 形式豁免（无 PYSEC 号时按 CVE 号写）也必须被 D3 解析到并出现在分诊文档
    cve_ignores = _pip_audit_cve_ignores()
    assert "CVE-2026-137940" in cve_ignores
    assert all(c in _TRIAGE.read_text(encoding="utf-8") for c in cve_ignores)

    # 输入名写错必须被抓到
    for wf in _IMAGE_WFS:
        text = wf.read_text(encoding="utf-8")
        assert f"{_TRIVY_INPUT}:" in text, f"{wf.name} 现在就没接上豁免"
        assert "ignorefile:" not in text, f"{wf.name} 里混进了 trivy-action 不认的输入名"
        mutated = text.replace(f"{_TRIVY_INPUT}:", "ignorefile:")
        assert f"{_TRIVY_INPUT}:" not in mutated, "判据不是恒真：把输入名换成错的那个之后必须失去匹配"


# ---------------------------------------------------------------------------
# D5 核心声明必须在两份钉版集里齐全（2026-09-21 由镜像内导入失败暴露）
# ---------------------------------------------------------------------------

# 便携包里 torch 家族是独立组件（CUDA wheel 不走 PyPI 默认索引），所以它们**理应**不在
# 钉版集中。allowlist 写死成这三条，是为了让"再加一个豁免"必须过一次评审。
_TORCH_TRIO = {"torch", "torchvision", "torchaudio"}


def _core_declared_names() -> set[str]:
    """requirements.txt（pyproject `[project].dependencies` 的同步产物）里的核心包名。"""
    names: set[str] = set()
    for line in _REQ.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "-")):
            continue
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", line)
        if m:
            names.add(_norm(m.group(1)))
    return names


def _unpinned_core(pins: dict[str, str], core: set[str]) -> set[str]:
    return {n for n in core if n not in pins} - _TORCH_TRIO


def test_core_dependencies_are_pinned_in_both_manifests() -> None:
    """第一方代码 import 的东西不能靠传递依赖碰运气。

    `app/integrated_app/vendor/voxcpm/model/voxcpm.py:29`、`voxcpm2.py:30` 在**模块顶层**
    `from einops import rearrange`，而 funasr / modelscope 只在 extras 里声明 einops
    （我们装的是无 extras 的核心集）—— docker-smoke 的镜像内导入探针第一次真跑就报
    `FAIL integrated_app.vendor.voxcpm ModuleNotFoundError No module named 'einops'`
    （run 35618578940）。本机 .venv 永远看不见这件事，因为 einops 是从训练链路
    （`pip show` 实测：conformer / vector-quantize-pytorch / indextts）传递进来的。
    `addict` 是同形状的缺席：已声明为生产依赖（modelscope 运行期要），却两份钉版集里都没有。
    """
    core = _core_declared_names()
    assert len(core) >= 25, f"只解析到 {len(core)} 个核心声明，本条的解析已失效"
    for manifest in (_LOCK, _SMALL):
        missing = _unpinned_core(_pins(manifest), core)
        assert not missing, (
            f"{manifest.name} 缺钉版：{sorted(missing)} —— 声明了却没钉，"
            "镜像与便携这类干净环境装不出来（开发 venv 里却因为传递依赖而照常能跑）"
        )


def test_d5_guard_is_not_vacuous() -> None:
    """变异自证：把 einops 的钉版摘掉，D5 必须变红。"""
    core = _core_declared_names()
    assert "einops" in core, "einops 不在核心声明里 —— D5 的前提（我们自己顶层 import 它）已不成立"
    pins = _pins(_LOCK)
    assert "einops" in pins, "锁里没有 einops，D5 现在本该红"
    stripped = {k: v for k, v in pins.items() if k != "einops"}
    assert "einops" in _unpinned_core(stripped, core), "摘掉钉版却不被抓到 = D5 在空转"
    # 反向：torch 三件套缺席是设计如此，不能因为"缺钉版"把便携包判红
    assert _unpinned_core({k: v for k, v in _pins(_SMALL).items() if not k.startswith("torch")}, core) == set(), (
        "torch 家族应当被 allowlist 排除，否则便携包永远红"
    )
