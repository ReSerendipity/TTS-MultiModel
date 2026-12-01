"""参考音频上传策略与 upload_id 路径映射的离线单元测试。

所有文件写入均重定向到 pytest 临时目录；不启动模型，不接触真实 outputs/。
"""

import asyncio
import io
import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf
import yaml
from fastapi import HTTPException, UploadFile
from fastapi.responses import HTMLResponse

from integrated_app import utils as app_utils
from integrated_app.config_models import SecurityConfig
from integrated_app.routes import audio as audio_routes
from integrated_app.routes.generate import utils as generate_utils
from integrated_app.routes.generate.voxcpm2 import clone as clone_routes
from integrated_app.routes.generate.voxcpm2 import streaming as streaming_routes

_VALID_ID = "upload_" + "a" * 32


def _wav_bytes(duration_s: float, amplitude: float = 0.1, sample_rate: int = 16000) -> bytes:
    """在内存中生成真实 WAV，供魔数、时长和 RMS 校验共同消费。"""
    sample_count = int(round(duration_s * sample_rate))
    t = np.arange(sample_count, dtype=np.float64) / sample_rate
    data = (amplitude * np.sin(2 * np.pi * 440.0 * t)).astype(np.float32)
    buffer = io.BytesIO()
    sf.write(buffer, data, sample_rate, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


def _upload(duration_s: float = 5.0, amplitude: float = 0.1, filename: str = "reference.wav") -> UploadFile:
    return UploadFile(
        file=io.BytesIO(_wav_bytes(duration_s, amplitude)),
        filename=filename,
    )


def _json_body(response) -> dict:
    return json.loads(response.body)


@pytest.fixture
def isolated_upload_dirs(tmp_path, monkeypatch):
    """隔离三个模块的 SAVE_DIR，并固定参考音频时长配置。"""
    save_dir = tmp_path / "outputs"
    monkeypatch.setattr(app_utils, "SAVE_DIR", str(save_dir))
    monkeypatch.setattr(audio_routes, "SAVE_DIR", str(save_dir))
    monkeypatch.setattr(generate_utils, "SAVE_DIR", str(save_dir))

    config = SimpleNamespace(
        pydantic_config=SimpleNamespace(
            security=SimpleNamespace(
                reference_audio_min_seconds=3.0,
                reference_audio_max_seconds=30.0,
            )
        )
    )
    monkeypatch.setattr(generate_utils, "get_config", lambda: config)

    def fake_error_html(_request, message, title_key="gen_failed", status_code=400, **_kwargs):
        return HTMLResponse(content=message, status_code=status_code)

    monkeypatch.setattr(generate_utils, "_error_html", fake_error_html)
    return save_dir


class TestUploadId:
    def test_new_ids_are_strict_and_unique(self):
        ids = {app_utils.new_upload_id() for _ in range(100)}
        assert len(ids) == 100
        assert all(re.fullmatch(r"upload_[0-9a-f]{32}", upload_id) for upload_id in ids)

    @pytest.mark.parametrize(
        "value",
        [
            None,
            "",
            "upload_",
            "upload_" + "a" * 31,
            "upload_" + "a" * 33,
            "upload_" + "A" * 32,
            "upload_" + "g" * 32,
            _VALID_ID + "\n",
            "../" + _VALID_ID,
            _VALID_ID + ".wav",
        ],
    )
    def test_invalid_ids_are_rejected(self, value):
        assert app_utils.is_upload_id(value) is False
        assert app_utils.resolve_uploaded_audio_id(value) is None

    def test_valid_id_resolves_unique_file(self, isolated_upload_dirs):
        uploads = isolated_upload_dirs / "uploads"
        uploads.mkdir(parents=True)
        expected = uploads / f"{_VALID_ID}.wav"
        expected.write_bytes(b"audio")

        resolved = app_utils.resolve_uploaded_audio_id(_VALID_ID)

        assert resolved is not None
        assert Path(resolved) == expected.resolve()

    def test_missing_id_returns_none(self, isolated_upload_dirs):
        assert app_utils.resolve_uploaded_audio_id(_VALID_ID) is None

    def test_multiple_matches_return_none(self, isolated_upload_dirs):
        uploads = isolated_upload_dirs / "uploads"
        uploads.mkdir(parents=True)
        (uploads / f"{_VALID_ID}.wav").write_bytes(b"audio")
        (uploads / f"{_VALID_ID}.mp3").write_bytes(b"audio")

        assert app_utils.resolve_uploaded_audio_id(_VALID_ID) is None

    def test_does_not_search_outside_uploads(self, isolated_upload_dirs):
        isolated_upload_dirs.mkdir(parents=True)
        (isolated_upload_dirs / f"{_VALID_ID}.wav").write_bytes(b"audio")
        assert app_utils.resolve_uploaded_audio_id(_VALID_ID) is None

    def test_symlink_escape_returns_none(self, isolated_upload_dirs, tmp_path):
        uploads = isolated_upload_dirs / "uploads"
        uploads.mkdir(parents=True)
        outside = tmp_path / "outside.wav"
        outside.write_bytes(b"audio")
        link = uploads / f"{_VALID_ID}.wav"
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip("当前平台不允许创建符号链接")

        assert app_utils.resolve_uploaded_audio_id(_VALID_ID) is None


class TestResolveReferenceAudioPath:
    @pytest.mark.parametrize("value", [None, ""])
    def test_empty_value_means_unspecified(self, value):
        assert generate_utils.resolve_reference_audio_path(value) is None

    def test_valid_upload_id_resolves_to_path(self, isolated_upload_dirs):
        uploads = isolated_upload_dirs / "uploads"
        uploads.mkdir(parents=True)
        expected = uploads / f"{_VALID_ID}.wav"
        expected.write_bytes(b"audio")

        assert generate_utils.resolve_reference_audio_path(_VALID_ID) == str(expected.resolve())

    @pytest.mark.parametrize(
        "value",
        [
            "C:/fake/reference.wav",
            "/tmp/reference.wav",
            "../reference.wav",
            "reference.wav",
            "upload_" + "A" * 32,
            _VALID_ID,
        ],
    )
    def test_illegal_id_or_arbitrary_path_is_rejected(self, value, isolated_upload_dirs):
        with pytest.raises(ValueError, match="upload_id"):
            generate_utils.resolve_reference_audio_path(value)


class TestIndependentUpload:
    def test_returns_only_upload_id_and_resolves(self, isolated_upload_dirs):
        response = asyncio.run(audio_routes.upload_audio(_upload()))

        assert response.status_code == 200
        payload = _json_body(response)
        assert set(payload) == {"status", "upload_id"}
        assert payload["status"] == "ok"
        upload_id = payload["upload_id"]
        assert app_utils.is_upload_id(upload_id)
        resolved = app_utils.resolve_uploaded_audio_id(upload_id)
        assert resolved is not None
        assert Path(resolved).parent == (isolated_upload_dirs / "uploads").resolve()
        assert Path(resolved).name == f"{upload_id}.wav"
        assert Path(resolved).is_file()
        assert str(isolated_upload_dirs) not in response.body.decode("utf-8")

    def test_exact_30_second_boundary_passes(self, isolated_upload_dirs):
        response = asyncio.run(audio_routes.upload_audio(_upload(duration_s=30.0)))

        assert response.status_code == 200
        assert app_utils.is_upload_id(_json_body(response)["upload_id"])

    def test_31_seconds_returns_413_and_cleans_file(self, isolated_upload_dirs):
        response = asyncio.run(audio_routes.upload_audio(_upload(duration_s=31.0)))

        assert response.status_code == 413
        assert "时长超长" in _json_body(response)["message"]
        uploads = isolated_upload_dirs / "uploads"
        assert uploads.is_dir()
        assert list(uploads.iterdir()) == []

    def test_too_short_returns_400_and_cleans_file(self, isolated_upload_dirs):
        response = asyncio.run(audio_routes.upload_audio(_upload(duration_s=2.9)))

        assert response.status_code == 400
        assert "时长过短" in _json_body(response)["message"]
        assert list((isolated_upload_dirs / "uploads").iterdir()) == []

    def test_near_silence_returns_400_and_cleans_file(self, isolated_upload_dirs):
        response = asyncio.run(audio_routes.upload_audio(_upload(duration_s=5.0, amplitude=0.0)))

        assert response.status_code == 400
        assert "静音" in _json_body(response)["message"]
        assert list((isolated_upload_dirs / "uploads").iterdir()) == []

    def test_undecodable_audio_returns_400_and_cleans_file(self, isolated_upload_dirs):
        malformed = UploadFile(file=io.BytesIO(b"RIFF\x24\x00\x00\x00WAVE"), filename="broken.wav")

        response = asyncio.run(audio_routes.upload_audio(malformed))

        assert response.status_code == 400
        assert "无法解码" in _json_body(response)["message"]
        assert list((isolated_upload_dirs / "uploads").iterdir()) == []

    def test_unexpected_validation_failure_cleans_file(self, isolated_upload_dirs, monkeypatch):
        def fail_validation(*_args, **_kwargs):
            raise RuntimeError("validation failed")

        monkeypatch.setattr(audio_routes, "validate_reference_audio_quality", fail_validation)

        response = asyncio.run(audio_routes.upload_audio(_upload()))

        assert response.status_code == 500
        assert list((isolated_upload_dirs / "uploads").iterdir()) == []

    def test_http_exception_also_cleans_file(self, isolated_upload_dirs, monkeypatch):
        async def fail_stream(_file, dest_path):
            Path(dest_path).write_bytes(b"partial")
            raise HTTPException(status_code=400, detail="rejected")

        monkeypatch.setattr(audio_routes, "_stream_upload_to_disk", fail_stream)

        with pytest.raises(HTTPException):
            asyncio.run(audio_routes.upload_audio(_upload()))

        assert list((isolated_upload_dirs / "uploads").iterdir()) == []


class TestGenericUploadPolicy:
    def test_exact_30_second_boundary_passes(self, isolated_upload_dirs):
        path, error = asyncio.run(generate_utils.save_uploaded_audio(SimpleNamespace(), _upload(duration_s=30.0)))

        assert error is None
        assert path is not None
        assert Path(path).is_file()
        assert Path(path).parent == (isolated_upload_dirs / "uploads").resolve()

    def test_over_max_returns_413_and_cleans_file(self, isolated_upload_dirs):
        path, error = asyncio.run(generate_utils.save_uploaded_audio(SimpleNamespace(), _upload(duration_s=31.0)))

        assert path is None
        assert error is not None
        assert error.status_code == 413
        assert "时长超长" in error.body.decode("utf-8")
        assert list((isolated_upload_dirs / "uploads").iterdir()) == []

    def test_undecodable_audio_returns_400_and_cleans_file(self, isolated_upload_dirs):
        malformed = UploadFile(file=io.BytesIO(b"RIFF\x24\x00\x00\x00WAVE"), filename="broken.wav")

        path, error = asyncio.run(generate_utils.save_uploaded_audio(SimpleNamespace(), malformed))

        assert path is None
        assert error is not None
        assert error.status_code == 400
        assert "无法解码" in error.body.decode("utf-8")
        assert list((isolated_upload_dirs / "uploads").iterdir()) == []


class TestVoxCPMReferenceResolution:
    @pytest.fixture
    def clone_harness(self, monkeypatch):
        captured: dict[str, object] = {}

        class FakeEngine:
            def generate_voice_clone(self, **kwargs):
                captured.update(kwargs)
                return "out.wav", "ok"

            def generate_ultimate_clone(self, *args, **kwargs):
                captured["reference_audio_path"] = args[2]
                captured.update(kwargs)
                return "out.wav", "ok"

        async def fake_execute(_request, **kwargs):
            return kwargs["run_fn"]()

        def fake_error_html(_request, message, status_code=400, **_kwargs):
            return HTMLResponse(content=message, status_code=status_code)

        monkeypatch.setattr(clone_routes, "_check_clone_consent", lambda *_args, **_kwargs: None)
        monkeypatch.setattr(clone_routes, "pre_validate", lambda *_args, **_kwargs: None)
        monkeypatch.setattr(clone_routes, "_execute_generation", fake_execute)
        monkeypatch.setattr(clone_routes, "_error_html", fake_error_html)
        monkeypatch.setattr(clone_routes.registry, "get_current_engine", lambda: FakeEngine())
        return captured

    @staticmethod
    def _run_clone(endpoint, ref_audio_path: str, upload=None, persona_name: str = ""):
        kwargs = {
            "request": SimpleNamespace(state=SimpleNamespace(request_id="test")),
            "text": "你好世界",
            "instruction": "",
            "ref_audio_path": ref_audio_path,
            "persona_name": persona_name,
            "cfg": 2.0,
            "norm": "true",
            "denoise": "true",
            "steps": 10,
            "ref_audio_upload": upload,
            "lang": "Auto",
            "tempo_factor": 1.0,
            "voice_enhancement": "false",
            "target_lufs": -16.0,
            "has_consent": True,
        }
        if endpoint is clone_routes.generate_voxcpm_ultimate:
            kwargs.update(seed=-1, denoise_strength=None, ref_text="")
        return asyncio.run(endpoint(**kwargs))

    @pytest.mark.parametrize(
        "endpoint",
        [clone_routes.generate_voxcpm_clone, clone_routes.generate_voxcpm_ultimate],
        ids=["clone", "ultimate"],
    )
    def test_upload_id_reaches_engine(self, endpoint, isolated_upload_dirs, clone_harness):
        uploads = isolated_upload_dirs / "uploads"
        uploads.mkdir(parents=True)
        expected = uploads / f"{_VALID_ID}.wav"
        expected.write_bytes(b"audio")

        self._run_clone(endpoint, _VALID_ID)

        assert clone_harness["reference_audio_path"] == str(expected.resolve())

    @pytest.mark.parametrize(
        "endpoint",
        [clone_routes.generate_voxcpm_clone, clone_routes.generate_voxcpm_ultimate],
        ids=["clone", "ultimate"],
    )
    def test_arbitrary_local_path_is_rejected_before_engine(self, endpoint, clone_harness):
        response = self._run_clone(endpoint, "C:/fake/reference.wav")

        assert response.status_code == 400
        assert "upload_id" in response.body.decode("utf-8")
        assert "reference_audio_path" not in clone_harness

    @pytest.mark.parametrize(
        "endpoint",
        [clone_routes.generate_voxcpm_clone, clone_routes.generate_voxcpm_ultimate],
        ids=["clone", "ultimate"],
    )
    def test_upload_file_keeps_priority_over_invalid_id(
        self, endpoint, isolated_upload_dirs, clone_harness, monkeypatch
    ):
        uploaded_path = isolated_upload_dirs / "direct-upload.wav"
        uploaded_path.parent.mkdir(parents=True)
        uploaded_path.write_bytes(b"audio")

        async def fake_save(_request, _file):
            return str(uploaded_path), None

        monkeypatch.setattr(clone_routes, "save_uploaded_audio", fake_save)

        self._run_clone(endpoint, "C:/fake/reference.wav", upload=_upload())

        assert clone_harness["reference_audio_path"] == str(uploaded_path)

    def test_streaming_resolves_upload_id(self, isolated_upload_dirs, monkeypatch):
        uploads = isolated_upload_dirs / "uploads"
        uploads.mkdir(parents=True)
        expected = uploads / f"{_VALID_ID}.wav"
        expected.write_bytes(b"audio")
        monkeypatch.setattr(
            streaming_routes,
            "_error_html",
            lambda _request, message, status_code=400, **_kwargs: HTMLResponse(message, status_code=status_code),
        )

        path, error = asyncio.run(
            streaming_routes._load_streaming_persona(SimpleNamespace(state=SimpleNamespace()), "", _VALID_ID)
        )

        assert error is None
        assert path == str(expected.resolve())

    def test_streaming_rejects_arbitrary_local_path(self, monkeypatch):
        monkeypatch.setattr(
            streaming_routes,
            "_error_html",
            lambda _request, message, status_code=400, **_kwargs: HTMLResponse(message, status_code=status_code),
        )

        path, error = asyncio.run(
            streaming_routes._load_streaming_persona(
                SimpleNamespace(state=SimpleNamespace()),
                "",
                "C:/fake/reference.wav",
            )
        )

        assert path is None
        assert error is not None
        assert error.status_code == 400
        assert "upload_id" in error.body.decode("utf-8")

    def test_streaming_persona_keeps_priority_over_invalid_id(self, monkeypatch):
        persona_path = str(Path.cwd() / "persona.wav")

        async def fake_persona(_request, _name):
            return persona_path, None

        monkeypatch.setattr("integrated_app.persona_manager.get_persona_consent_state", lambda _name: "self")
        monkeypatch.setattr("integrated_app.security.audit.log_audit", lambda *_args, **_kwargs: None)
        monkeypatch.setattr(streaming_routes, "resolve_persona_ref", fake_persona)

        path, error = asyncio.run(
            streaming_routes._load_streaming_persona(
                SimpleNamespace(state=SimpleNamespace(request_id="test")),
                "persona",
                "C:/fake/reference.wav",
                allow_missing=False,
            )
        )

        assert error is None
        assert path == persona_path


class TestReferenceAudioConfiguration:
    def test_model_default_is_30_seconds(self):
        assert SecurityConfig().reference_audio_max_seconds == 30.0

    def test_yaml_is_synchronized(self):
        config_path = Path(__file__).resolve().parent.parent / "config.yaml"
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        assert raw["security"]["reference_audio_max_seconds"] == 30.0
