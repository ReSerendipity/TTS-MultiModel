"""音色 × 四主引擎适配矩阵单测。

契约唯一事实源：``docs/persona-engine-matrix-v1.md``（2026-12-23 冻结，P1=400）。
覆盖：四枚举 / consent warning 矩阵 / ui_entry 与「仅 API」/ breeze 缺 .txt /
400 与 404 / 派生缓存 / 语言 / 路由漂移 / 只读约束 / `/api/persona/table` 5 列不变。
"""

import json
import re
from types import SimpleNamespace

import pytest

from integrated_app import persona_engine_matrix as matrix
from integrated_app import persona_manager as pm


def _write_persona(
    root,
    name: str = "阿岚",
    *,
    txt: str | None = "你好，这是参考音频的转写。",
    language: str = "zh",
    consent: str = "unverified",
) -> str:
    """在临时 PERSONA_DIR 内写一套音色三件套（wav/txt/metadata）。"""
    (root / f"{name}.wav").write_bytes(b"RIFF0000WAVEfmt ")
    if txt is not None:
        (root / f"{name}.txt").write_text(txt, encoding="utf-8")
    (root / f"{name}.metadata.json").write_text(
        json.dumps({"name": name, "language": language, "consent_state": consent}, ensure_ascii=False),
        encoding="utf-8",
    )
    return name


@pytest.fixture
def persona_root(tmp_path, monkeypatch):
    """把 persona_manager.PERSONA_DIR 指到临时目录。"""
    monkeypatch.setattr(pm, "PERSONA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def fake_registry(monkeypatch):
    """固定运行时状态位，避免其它用例改动全局 registry 影响断言。"""
    fake = SimpleNamespace(current_engine="breeze-tts2", is_voxcpm_ready=lambda: False)
    monkeypatch.setattr(matrix, "registry", fake)
    return fake


@pytest.fixture
def clone_allowed(monkeypatch):
    """security.clone_unverified_allow = True（Pydantic 默认值）。"""
    cfg = SimpleNamespace(
        pydantic_config=SimpleNamespace(security=SimpleNamespace(clone_unverified_allow=True)),
    )
    monkeypatch.setattr(matrix, "get_config", lambda: cfg)


def _build(name: str) -> dict:
    profile = pm.load_voice_profile(name)
    assert profile is not None
    return matrix.build_engine_matrix(profile)


def _engine(result: dict, name: str) -> dict:
    return next(item for item in result["engines"] if item["engine"] == name)


def _codes(engine: dict, usage: str | None = None) -> list[str]:
    return [warning["code"] for warning in engine["warnings"] if usage is None or warning.get("usage") == usage]


class TestMatrixShape:
    def test_fixed_engine_order_and_summary(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root)
        result = _build(name)

        assert result["name"] == name
        assert re.fullmatch(r"[0-9a-f]{16}", result["fingerprint"])
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}", result["generated_at"])
        assert [item["engine"] for item in result["engines"]] == list(matrix.ENGINE_ORDER)

        summary = result["summary"]
        assert summary["engines_total"] == 4
        assert set(summary["status_counts"]) == set(matrix.STATUS_ENUM)
        assert summary["status_counts"] == {"usable": 4, "missing_asset": 0, "unsupported": 0, "unknown": 0}
        assert summary["ui_ready_engines"] == ["breeze-tts2", "indextts2", "indextts20", "voxcpm2"]
        assert summary["api_only_engines"] == []
        assert summary["policy"] == {
            "clone_unverified_allow": True,
            "current_engine": "breeze-tts2",
            "voxcpm2_ready": False,
        }
        assert [item["name"] for item in summary["excluded"]] == [
            "voicebox",
            "step-audio-editx",
            "SenseVoiceSmall",
            "speech_zipenhancer",
        ]
        assert all(item["evidence"] for item in summary["excluded"])
        assert summary["unknowns"] == []

    def test_usages_and_ui_entry(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root)
        result = _build(name)

        vox = _engine(result, "voxcpm2")
        assert vox["status"] == "usable"
        assert vox["usages"] == list(matrix.USAGE_ORDER)
        assert vox["ui_entry"] == {
            "clone": "select",
            "ultimate": "select",
            "design_anchor": "select",
            "script": "datalist",
            "streaming": "select",
        }
        assert vox["ui_tabs"] == ["script", "ultimate_clone", "voice_clone", "voice_design"]

        breeze = _engine(result, "breeze-tts2")
        assert breeze["status"] == "usable"
        assert breeze["usages"] == ["clone", "ultimate"]
        assert breeze["ui_entry"] == {"clone": "select", "ultimate": "select"}
        assert breeze["ui_tabs"] == ["breeze_clone", "breeze_direction"]

        indextts25 = _engine(result, "indextts2")
        assert indextts25["ui_entry"] == {"clone": "select"}
        assert indextts25["ui_tabs"] == ["indextts2_clone"]

        indextts20 = _engine(result, "indextts20")
        assert indextts20["ui_entry"] == {"clone": "select"}
        assert indextts20["ui_tabs"] == ["indextts20_clone"]

        for engine in result["engines"]:
            assert set(engine["usages"]) <= set(engine["ui_entry"])
            assert engine["evidence"], "evidence 至少 1 条"

    def test_invariants_hold(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root)
        result = _build(name)
        for engine in result["engines"]:
            assert (engine["missing"] != []) is (engine["status"] == "missing_asset")
            assert set(engine["missing"]) <= {"txt"}
            assert (engine["ui_tabs"] == []) is (
                not engine["ui_entry"] or all(value == "none" for value in engine["ui_entry"].values())
            )


class TestStatusEnum:
    def test_aggregate_status_four_enums(self):
        assert matrix.aggregate_status(["usable", "unsupported", "unknown"]) == "usable"
        assert matrix.aggregate_status(["unsupported", "missing_asset", "unknown"]) == "missing_asset"
        assert matrix.aggregate_status(["unsupported", "unknown"]) == "unknown"
        assert matrix.aggregate_status(["unsupported"] * 5) == "unsupported"

    def test_unsupported_usages_are_reported_per_usage(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root)
        result = _build(name)

        indextts = _engine(result, "indextts2")
        assert indextts["usages"] == ["clone"]
        assert indextts["ui_entry"] == {"clone": "select"}
        assert indextts["ui_tabs"] == ["indextts2_clone"]
        assert {item["usage"] for item in indextts["evidence"]} >= {
            "clone",
            "ultimate",
            "design_anchor",
            "script",
            "streaming",
        }

    def test_unregistered_engine_is_unknown(self, persona_root, fake_registry, clone_allowed, monkeypatch):
        name = _write_persona(persona_root)
        monkeypatch.setattr(
            matrix.engine_registry,
            "is_registered",
            lambda engine: engine != "breeze-tts2",
        )
        result = _build(name)

        breeze = _engine(result, "breeze-tts2")
        assert breeze["status"] == "unknown"
        assert breeze["usages"] == []
        assert result["summary"]["status_counts"]["unknown"] == 1
        assert result["summary"]["unknowns"][0]["engine"] == "breeze-tts2"
        assert result["summary"]["unknowns"][0]["verify"]

    def test_route_drift_marks_usage_unknown(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root)
        profile = pm.load_voice_profile(name)
        assert profile is not None
        result = matrix.build_engine_matrix(profile, app_routes=[])

        assert result["summary"]["status_counts"]["unknown"] == 4
        assert all(engine["status"] == "unknown" for engine in result["engines"])
        assert any(item["usage"] == "clone" for item in result["summary"]["unknowns"])


class TestBreezeMissingTxt:
    def test_missing_txt_is_missing_asset(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root, txt=None)
        result = _build(name)

        breeze = _engine(result, "breeze-tts2")
        assert breeze["status"] == "missing_asset"
        assert breeze["missing"] == ["txt"]
        assert breeze["usages"] == []
        assert breeze["ui_entry"] == {}
        assert _codes(breeze, "clone").count("ref_text_required") == 1
        assert _codes(breeze, "ultimate").count("ref_text_required") == 1
        assert "缺 .txt" in breeze["note"]
        assert result["summary"]["status_counts"]["missing_asset"] == 1
        assert "breeze-tts2" not in result["summary"]["api_only_engines"]


class TestConsentWarnings:
    def test_unverified_default_allow(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root, consent="unverified")
        vox = _engine(_build(name), "voxcpm2")

        assert vox["status"] == "usable"
        assert _codes(vox, "clone") == ["consent_unverified"]
        assert _codes(vox, "ultimate") == ["consent_unverified"]
        assert _codes(vox, "streaming") == ["consent_audit_only"]
        assert _codes(vox, "design_anchor") == ["consent_not_checked"]
        assert _codes(vox, "script") == ["consent_not_checked"]
        assert "consent_would_be_rejected" not in _codes(vox)
        assert vox["status"] == "usable", "consent warning 不得改变 status"

    def test_unverified_rejected_when_switch_off(self, persona_root, fake_registry, monkeypatch):
        cfg = SimpleNamespace(
            pydantic_config=SimpleNamespace(security=SimpleNamespace(clone_unverified_allow=False)),
        )
        monkeypatch.setattr(matrix, "get_config", lambda: cfg)
        name = _write_persona(persona_root, consent="unverified")
        result = _build(name)

        for engine_name in ("voxcpm2", "indextts2", "indextts20", "breeze-tts2"):
            engine = _engine(result, engine_name)
            assert "consent_would_be_rejected" in _codes(engine)
            assert engine["status"] == "usable"
        assert result["summary"]["policy"]["clone_unverified_allow"] is False

    def test_granted_consent_has_no_unverified_warning(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root, consent="granted")
        result = _build(name)

        for engine in result["engines"]:
            assert "consent_unverified" not in _codes(engine)
            assert "consent_would_be_rejected" not in _codes(engine)
        vox = _engine(result, "voxcpm2")
        assert _codes(vox, "streaming") == ["consent_audit_only"]
        assert _codes(vox, "design_anchor") == ["consent_not_checked"]
        assert _codes(vox, "script") == ["consent_not_checked"]


class TestRuntimeWarnings:
    def test_indextts_derived_cache_missing(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root)
        result = _build(name)

        for engine_name in ("indextts2", "indextts20"):
            engine = _engine(result, engine_name)
            assert "derived_cache_missing" in _codes(engine, "clone")
            assert engine["status"] == "usable"
        assert _engine(result, "indextts2")["ui_tabs"] == ["indextts2_clone"]
        assert _engine(result, "indextts20")["ui_tabs"] == ["indextts20_clone"]
        assert result["summary"]["api_only_engines"] == []

    def test_language_unsupported_is_warning_only(self, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root, language="ja")
        result = _build(name)

        assert "language_unsupported" not in _codes(_engine(result, "voxcpm2"))
        assert "language_unsupported" not in _codes(_engine(result, "indextts2"))
        assert "language_unsupported" in _codes(_engine(result, "indextts20"))
        assert "language_unsupported" in _codes(_engine(result, "breeze-tts2"))
        assert result["summary"]["status_counts"]["usable"] == 4
        assert result["summary"]["unknowns"] == []


class TestReadOnly:
    def test_does_not_call_embedding_loader(self, persona_root, fake_registry, clone_allowed, monkeypatch):
        def _boom(_name):
            raise AssertionError("矩阵不得调用 load_persona_embedding")

        monkeypatch.setattr(pm, "load_persona_embedding", _boom)
        name = _write_persona(persona_root)
        result = _build(name)

        assert result["fingerprint"]
        assert not (persona_root / f"{name}.pt").exists(), "矩阵不得写盘生成 .pt"


class TestHttpContract:
    def test_success_response(self, client, persona_root, fake_registry, clone_allowed):
        name = _write_persona(persona_root)
        response = client.get(f"/api/persona/{name}/engine-matrix")

        assert response.status_code == 200
        data = response.json()
        assert set(data) == {"name", "fingerprint", "generated_at", "engines", "summary"}
        assert data["name"] == name
        assert [item["engine"] for item in data["engines"]] == list(matrix.ENGINE_ORDER)

    def test_invalid_id_returns_400(self, client, persona_root):
        response = client.get("/api/persona/bad%5Cname/engine-matrix")

        assert response.status_code == 400
        body = response.json()
        assert body["status"] == "error"
        assert body["code"] == "VALIDATION_ERROR"

    def test_unknown_persona_returns_404(self, client, persona_root):
        response = client.get("/api/persona/no_such_persona_xyz/engine-matrix")

        assert response.status_code == 404
        body = response.json()
        assert body["status"] == "error"
        assert body["code"] == "PERSONA_NOT_FOUND"

    def test_table_keeps_five_columns(self, client, persona_root):
        _write_persona(persona_root)
        response = client.get("/api/persona/table")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["total"] == 1
        assert all(len(row) == 5 for row in data["records"])
