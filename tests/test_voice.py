import io
import json
from pathlib import Path

import pytest

from app import voice


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return json.dumps({"transcript": "ಕನ್ನಡ ಟಿಪ್ಪಣಿಗಳನ್ನು ಹುಡುಕಿ", "language_code": "kn-IN", "language_probability": 0.98, "request_id": "test-request"}).encode()


class FakeTTSResponse(FakeResponse):
    def read(self):
        return json.dumps({"audios": ["UklGRg=="], "request_id": "tts-test"}).encode()


def test_sarvam_saaras_v4_multipart_contract(tmp_path: Path, monkeypatch):
    audio = tmp_path / "speech.webm"
    audio.write_bytes(b"real-audio-container-bytes")
    monkeypatch.setenv("SARVAM_API_KEY", "not-a-real-key")
    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"], captured["timeout"] = request, timeout
        return FakeResponse()

    monkeypatch.setattr(voice.urllib.request, "urlopen", fake_urlopen)
    result = voice.SARVAM.transcribe(audio)
    body = captured["request"].data
    assert b'saaras:v4' in body
    assert b'name="mode"\r\n\r\ncodemix' in body
    assert b'name="language_code"\r\n\r\nunknown' in body
    assert b"real-audio-container-bytes" in body
    assert captured["request"].headers["Api-subscription-key"] == "not-a-real-key"
    assert result["provider"] == "sarvam"
    assert result["language"] == "kn-IN"
    assert result["text"] == "ಕನ್ನಡ ಟಿಪ್ಪಣಿಗಳನ್ನು ಹುಡುಕಿ"


def test_auto_selects_sarvam_only_when_configured(monkeypatch):
    monkeypatch.setenv("FLOWFILES_STT_PROVIDER", "auto")
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    assert voice.SPEECH.selected_provider() == "local"
    monkeypatch.setenv("SARVAM_API_KEY", "configured")
    assert voice.SPEECH.selected_provider() == "local"
    assert voice.SPEECH.selected_provider(allow_cloud=True) == "sarvam"


def test_strict_sarvam_does_not_silently_fallback(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("FLOWFILES_STT_PROVIDER", "sarvam")
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    with pytest.raises(voice.TranscriptionError, match="not configured"):
        voice.SPEECH.transcribe(tmp_path / "missing.webm", allow_cloud=True)


def test_strict_sarvam_requires_cloud_consent(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("FLOWFILES_STT_PROVIDER", "sarvam")
    monkeypatch.setenv("SARVAM_API_KEY", "configured")
    with pytest.raises(voice.TranscriptionError, match="consent"):
        voice.SPEECH.transcribe(tmp_path / "never-read.webm", allow_cloud=False)


def test_local_mode_never_calls_sarvam(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("FLOWFILES_STT_PROVIDER", "local")
    monkeypatch.setenv("SARVAM_API_KEY", "configured")
    monkeypatch.setattr(voice.WHISPER, "transcribe", lambda path, language_code="unknown": {"text": "find notes", "provider": "faster-whisper"})
    monkeypatch.setattr(voice.SARVAM, "transcribe", lambda *args, **kwargs: pytest.fail("cloud was contacted"))
    assert voice.SPEECH.transcribe(tmp_path / "local.wav", allow_cloud=True)["provider"] == "faster-whisper"


def test_sarvam_bulbul_v4_contract(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "not-a-real-key")
    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"], captured["timeout"] = request, timeout
        return FakeTTSResponse()

    monkeypatch.setattr(voice.urllib.request, "urlopen", fake_urlopen)
    result = voice.SarvamBulbulTTS().synthesize("FlowFiles ready", "en-IN")
    payload = json.loads(captured["request"].data)
    assert payload["text"] == "FlowFiles ready"
    assert payload["language_code"] == "en-IN"
    assert payload["model"] == "bulbul:v4-flash"
    assert payload["speaker"] == "simran_en_customer"
    assert payload["output_audio_codec"] == "wav"
    assert "inputs" not in payload
    assert "target_language_code" not in payload
    assert result["provider"] == "sarvam"
    assert result["audio_base64"] == "UklGRg=="
