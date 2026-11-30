from __future__ import annotations

import json, math, mimetypes, os, threading, time, urllib.error, urllib.request, uuid
from pathlib import Path


class TranscriptionError(RuntimeError):
    pass


class LocalWhisper:
    model_name = os.getenv("FLOWFILES_WHISPER_MODEL", "base")
    name = "faster-whisper"

    def __init__(self):
        self._model, self._lock = None, threading.Lock()

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from faster_whisper import WhisperModel
                    self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8", local_files_only=True)
        return self._model

    def transcribe(self, path: Path, language_code: str = "unknown") -> dict:
        started = time.perf_counter()
        language = None if language_code == "unknown" else language_code.split("-", 1)[0]
        segments, info = self._load().transcribe(str(path), language=language, beam_size=3, vad_filter=True, vad_parameters={"min_silence_duration_ms": 400}, condition_on_previous_text=False)
        realized = list(segments)
        text = " ".join(segment.text.strip() for segment in realized).strip()
        confidence = sum(math.exp(min(0.0, s.avg_logprob)) for s in realized) / len(realized) if realized else 0.0
        return {"text": text, "language": info.language, "language_probability": round(info.language_probability, 4), "transcription_confidence": round(confidence, 4), "no_speech_probability": round(max((s.no_speech_prob for s in realized), default=1.0), 4), "duration_seconds": round(info.duration, 3), "transcription_seconds": round(time.perf_counter() - started, 3), "provider": self.name, "model": self.model_name}

    @property
    def loaded(self):
        return self._model is not None

    def ready(self):
        try:
            self._load()
            return True
        except Exception:
            return False


class SarvamSaaras:
    name, model = "sarvam", "saaras:v4"
    endpoint = os.getenv("SARVAM_STT_URL", "https://api.sarvam.ai/speech-to-text")

    @property
    def api_key(self):
        return os.getenv("SARVAM_API_KEY", "").strip()

    def ready(self):
        return bool(self.api_key)

    def transcribe(self, path: Path, language_code: str = "unknown") -> dict:
        if not self.api_key:
            raise TranscriptionError("SARVAM_API_KEY is not configured")
        started, boundary = time.perf_counter(), f"flowfiles-{uuid.uuid4().hex}"
        mode = os.getenv("SARVAM_STT_MODE", "codemix").strip().lower()
        if mode not in {"transcribe", "codemix", "translit", "verbatim"}:
            raise TranscriptionError("SARVAM_STT_MODE must be transcribe, codemix, translit, or verbatim")
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in {"model": self.model, "mode": mode, "language_code": language_code}.items()]
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        parts += [f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\nContent-Type: {mime}\r\n\r\n'.encode() + path.read_bytes() + b"\r\n", f"--{boundary}--\r\n".encode()]
        request = urllib.request.Request(self.endpoint, data=b"".join(parts), method="POST", headers={"api-subscription-key": self.api_key, "Content-Type": f"multipart/form-data; boundary={boundary}", "Accept": "application/json"})
        try:
            timeout = min(30.0, max(3.0, float(os.getenv("SARVAM_TIMEOUT_SECONDS", "8"))))
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            raise TranscriptionError(f"Sarvam STT returned HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise TranscriptionError("Sarvam STT is temporarily unreachable") from exc
        text = str(payload.get("transcript") or "").strip()
        return {"text": text, "language": payload.get("language_code"), "language_probability": payload.get("language_probability"), "transcription_confidence": None, "no_speech_probability": 0.0 if text else 1.0, "duration_seconds": None, "transcription_seconds": round(time.perf_counter() - started, 3), "provider": self.name, "model": self.model, "mode": mode, "request_id": payload.get("request_id")}


class SarvamBulbulTTS:
    """Natural multilingual TTS with Sarvam Bulbul v4 Flash.

    The browser must not silently switch speech providers when Sarvam is
    configured; callers receive an explicit error and can keep spoken output
    muted instead.
    """
    name, model = "sarvam", "bulbul:v4-flash"
    endpoint = os.getenv("SARVAM_TTS_URL", "https://api.sarvam.ai/text-to-speech")
    _request_lock = threading.Lock()

    @property
    def api_key(self):
        return os.getenv("SARVAM_API_KEY", "").strip()

    def ready(self):
        return bool(self.api_key)

    def synthesize(self, text: str, language_code: str = "en-IN", speaker: str | None = None) -> dict:
        started = time.perf_counter()
        if not self.api_key:
            return {"audio_base64": None, "provider": "sarvam", "error": "SARVAM_API_KEY not configured"}
        payload = {
            "text": text[:500],
            "language_code": language_code,
            "speaker": speaker or os.getenv("SARVAM_TTS_SPEAKER", "simran_en_customer"),
            "pitch": 0,
            "pace": 1.05,
            "loudness": 1.2,
            "speech_sample_rate": 22050,
            "enable_preprocessing": True,
            "output_audio_codec": "wav",
            "model": self.model
        }
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=data,
            method="POST",
            headers={"api-subscription-key": self.api_key, "Content-Type": "application/json", "Accept": "application/json"}
        )
        try:
            # Serialize synthesis requests so a repeated click cannot overlap
            # cloud calls or produce out-of-order spoken feedback.
            with self._request_lock, urllib.request.urlopen(request, timeout=8.0) as resp:
                result = json.loads(resp.read().decode())
                audios = result.get("audios") or []
                if audios:
                    return {"audio_base64": audios[0], "provider": "sarvam", "format": "wav", "speaker": payload["speaker"], "tts_seconds": round(time.perf_counter() - started, 3)}
        except Exception as exc:
            return {"audio_base64": None, "provider": "sarvam", "error": "Sarvam TTS is temporarily unavailable", "tts_seconds": round(time.perf_counter() - started, 3)}
        return {"audio_base64": None, "provider": "sarvam", "error": "Sarvam returned no audio", "tts_seconds": round(time.perf_counter() - started, 3)}


BULBUL = SarvamBulbulTTS()


WHISPER, SARVAM = LocalWhisper(), SarvamSaaras()


class SpeechRouter:
    def __init__(self):
        self._warmup_state = "idle"
        self._warmup_seconds = None
        self._warmup_lock = threading.Lock()

    def configured_provider(self):
        value = os.getenv("FLOWFILES_STT_PROVIDER", "auto").strip().lower()
        if value not in {"auto", "local", "sarvam"}:
            raise TranscriptionError("FLOWFILES_STT_PROVIDER must be auto, local, or sarvam")
        return value

    def selected_provider(self, allow_cloud: bool = False):
        configured = self.configured_provider()
        wants_cloud = configured == "sarvam" or (configured == "auto" and SARVAM.ready())
        return "sarvam" if wants_cloud and allow_cloud else "local"

    def transcribe(self, path: Path, language_code: str = "unknown", allow_cloud: bool = False):
        configured = self.configured_provider()
        if configured == "sarvam" and not allow_cloud:
            raise TranscriptionError("Cloud speech consent is required before sending audio to Sarvam")
        if self.selected_provider(allow_cloud) == "local":
            result = WHISPER.transcribe(path, language_code)
            if configured == "auto" and SARVAM.ready() and not allow_cloud:
                result["cloud_not_used"] = "consent_not_granted"
            return result
        try:
            return SARVAM.transcribe(path, language_code)
        except TranscriptionError as exc:
            if self.configured_provider() == "sarvam":
                raise
            result = WHISPER.transcribe(path, language_code)
            result.update(fallback_from="sarvam", fallback_reason=str(exc))
            return result

    def start_warmup(self):
        with self._warmup_lock:
            if self._warmup_state != "idle":
                return
            self._warmup_state = "warming"
        def load():
            started = time.perf_counter()
            try:
                WHISPER._load()
                self._warmup_state = "ready"
            except Exception:
                self._warmup_state = "error"
            finally:
                self._warmup_seconds = round(time.perf_counter() - started, 3)
        threading.Thread(target=load, name="flowfiles-stt-warmup", daemon=True).start()

    def capabilities(self, start_warmup: bool = False):
        if start_warmup and self.configured_provider() != "sarvam":
            self.start_warmup()
        configured = self.configured_provider()
        cloud_available = SARVAM.ready() and configured != "local"
        return {"voice_ready": cloud_available or WHISPER.loaded, "voice_provider": "sarvam" if cloud_available else "local", "voice_model": SARVAM.model if cloud_available else WHISPER.model_name, "sarvam_configured": SARVAM.ready(), "cloud_consent_required": cloud_available, "local_model_state": "ready" if WHISPER.loaded else self._warmup_state, "warmup_seconds": self._warmup_seconds, "voice_reason": None if cloud_available or WHISPER.loaded else "Local speech model is warming"}


SPEECH = SpeechRouter()
