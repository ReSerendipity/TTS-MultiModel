"""已保存音色直接接入 IndexTTS / Breeze 克隆页的回归测试。

覆盖：
- 4 个克隆/导演 tab 模板含 persona_name 下拉，且 persona_list 注入白名单覆盖它们；
- `/api/generate/indextts2` 支持 persona_name 回退解析、上传优先、授权门禁；
- 无参考音频时返回可选已保存音色的引导，而不是 500。
"""

from __future__ import annotations

import json
import types
from pathlib import Path

import numpy as np
import pytest
from fastapi.responses import HTMLResponse

from integrated_app.model_registry import registry
from integrated_app.routes.generate.indextts2 import synthesize as synth

_TABS_DIR = Path(__file__).resolve().parent.parent / "app" / "integrated_app" / "templates" / "tabs"


def _csrf_headers(client) -> dict[str, str]:
    client.get("/")
    return {"X-CSRF-Token": client.cookies.get("csrf_token") or "", "HX-Request": "true"}


def _write_persona(root: Path, name: str = "阿岚") -> None:
    (root / f"{name}.wav").write_bytes(b"RIFF0000WAVEfmt ")
    (root / f"{name}.txt").write_text("你好，这是参考音频的转写。", encoding="utf-8")
    (root / f"{name}.metadata.json").write_text(
        json.dumps({"name": name, "language": "zh", "consent_state": "verified"}, ensure_ascii=False),
        encoding="utf-8",
    )


class TestTemplateWiring:
    @pytest.mark.parametrize(
        ("tab", "selector_id"),
        [
            ("indextts2_clone.html", "it2c-persona-name"),
            ("indextts20_clone.html", "it20c-persona-name"),
            ("breeze_clone.html", "brzc-persona-name"),
            ("breeze_direction.html", "brzr-persona-name"),
        ],
    )
    def test_tab_has_persona_selector(self, tab: str, selector_id: str):
        html = (_TABS_DIR / tab).read_text(encoding="utf-8")
        assert 'name="persona_name"' in html
        assert f'id="{selector_id}"' in html
        assert 'hx-get="/api/persona/list"' in html

    def test_new_tabs_receive_persona_list(self, client, monkeypatch):
        from integrated_app.routes import tabs as tabs_routes

        monkeypatch.setattr(tabs_routes, "get_persona_list", lambda: ["阿岚"])
        for tab in ("indextts2_clone", "indextts20_clone", "breeze_clone", "breeze_direction"):
            resp = client.get(f"/tab/{tab}", headers={"HX-Request": "true"})
            assert resp.status_code == 200, f"{tab}: {resp.text[:200]}"
            assert 'name="persona_name"' in resp.text
            assert '<option value="阿岚">阿岚</option>' in resp.text


class TestIndexTTSPersonaRoute:
    @pytest.fixture
    def harness(self, client, tmp_path, monkeypatch):
        persona = "阿岚"
        _write_persona(tmp_path, persona)
        calls: dict = {}

        class FakeEngine:
            def infer(self, text, spk_audio_prompt, output_path=None, verbose=False, lang="Auto", **kwargs):
                calls["spk_audio_prompt"] = spk_audio_prompt
                calls["infer_text"] = text
                return 22050, np.zeros(160, dtype=np.int16), None

        engine = FakeEngine()
        monkeypatch.setattr(synth, "pre_validate", lambda *a, **k: None)
        monkeypatch.setattr(synth, "get_persona_consent_state", lambda _name: "verified")
        monkeypatch.setattr(registry, "current_engine", "indextts2", raising=False)
        monkeypatch.setattr(registry, "get_current_engine", lambda: engine)
        monkeypatch.setattr("integrated_app.generation.split_text_for_tts", lambda text: [text])
        monkeypatch.setattr("integrated_app.generation._save_wav_compatible", lambda *a, **k: None)
        monkeypatch.setattr("integrated_app.security.audit.log_audit", lambda *a, **k: None)

        async def fake_resolve(_request, name):
            calls["resolved_persona"] = name
            return str(tmp_path / f"{name}.wav"), None

        monkeypatch.setattr(synth, "resolve_persona_ref", fake_resolve)

        async def fake_save(_request, upload):
            if upload is not None and upload.filename == "ref.wav":
                upload_path = tmp_path / "upload.wav"
                upload_path.write_bytes(b"RIFF0000WAVEfmt ")
                calls["upload_path"] = str(upload_path)
                return str(upload_path), None
            return None, None

        monkeypatch.setattr(synth, "save_uploaded_audio", fake_save)

        async def fake_execute(_request, **kwargs):
            calls["voice_or_persona"] = kwargs["voice_or_persona"]
            kwargs["run_fn"]()
            return HTMLResponse('<div data-test="ok">ok</div>')

        monkeypatch.setattr(synth, "_execute_generation", fake_execute)
        return client, calls, persona, tmp_path

    def test_persona_is_resolved_to_reference_wav(self, harness):
        client, calls, persona, tmp_path = harness
        resp = client.post(
            "/api/generate/indextts2",
            data={"text": "你好", "expected_engine": "indextts2", "persona_name": persona},
            headers=_csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text[:400]
        assert calls["resolved_persona"] == persona
        assert calls["spk_audio_prompt"] == str(tmp_path / f"{persona}.wav")
        assert calls["voice_or_persona"] == persona
        assert 'data-test="ok"' in resp.text

    def test_upload_has_priority_over_persona(self, harness):
        client, calls, persona, _tmp_path = harness
        resp = client.post(
            "/api/generate/indextts2",
            data={
                "text": "你好",
                "expected_engine": "indextts2",
                "persona_name": persona,
                "has_consent": "true",
            },
            files={"ref_audio": ("ref.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
            headers=_csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text[:400]
        assert calls["spk_audio_prompt"] == calls["upload_path"]
        assert "resolved_persona" not in calls

    def test_unverified_persona_rejected_when_switch_off(self, harness, monkeypatch):
        client, calls, persona, _tmp_path = harness
        monkeypatch.setattr(synth, "get_persona_consent_state", lambda _name: "unverified")
        monkeypatch.setattr(
            "integrated_app.config.get_config",
            lambda: types.SimpleNamespace(
                pydantic_config=types.SimpleNamespace(security=types.SimpleNamespace(clone_unverified_allow=False))
            ),
        )
        resp = client.post(
            "/api/generate/indextts2",
            data={"text": "你好", "expected_engine": "indextts2", "persona_name": persona},
            headers=_csrf_headers(client),
        )
        assert resp.status_code == 400
        assert "缺少声音使用授权声明" in resp.text
        assert "spk_audio_prompt" not in calls

    def test_missing_reference_points_to_saved_voice(self, harness):
        client, calls, _persona, _tmp_path = harness
        resp = client.post(
            "/api/generate/indextts2",
            data={"text": "你好", "expected_engine": "indextts2"},
            headers=_csrf_headers(client),
        )
        assert resp.status_code == 400
        assert "已保存音色" in resp.text
        assert "spk_audio_prompt" not in calls
