"""Local-only MiMo Director speech support for Orch Lab.

The API key is encrypted with the Windows current-user DPAPI and kept outside
the repository. It is never placed in job state, logs, environment variables, or
child-process arguments.
"""
from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wintypes
import json
import os
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


MIMO_API_URL = "https://api.xiaomimimo.com/v1/chat/completions"
MIMO_MODEL = "mimo-v2.5-tts"
MIMO_VOICE = "default"
MIMO_FORMAT = "wav"
MAX_SPEECH_TEXT = 4000
MAX_SETTINGS_BODY = 16_384
MAX_SPEECH_BODY = 32_768
CONNECT_TIMEOUT = 5.0
READ_TIMEOUT = 20.0
MAX_AUDIO_BYTES = 16 * 1024 * 1024


class _Blob(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class MiMoError(RuntimeError):
    def __init__(self, code: str, status: int = 500) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


class MiMoSettings:
    def __init__(self, storage_dir: str | os.PathLike[str] | None = None) -> None:
        self._lock = threading.Lock()
        self.storage_dir = Path(
            storage_dir
            if storage_dir is not None
            else Path(os.environ.get("LOCALAPPDATA", Path.home())) / "OrchLab"
        )
        self.secret_path = self.storage_dir / "mimo-api-key.bin"

    def is_configured(self) -> bool:
        try:
            return self.secret_path.is_file() and self.secret_path.stat().st_size > 0
        except OSError:
            return False

    def save_key(self, key: str) -> None:
        if not _CRYPT_PROTECT_AVAILABLE:
            raise MiMoError("dpapi_unavailable", 500)
        protected = _dpapi_protect(key.encode("utf-8"))
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix="mimo-api-key.", suffix=".tmp", dir=str(self.storage_dir)
        )
        temp_path = Path(temp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(protected)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(temp_path, self.secret_path)
        except Exception as exc:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
            if isinstance(exc, MiMoError):
                raise
            raise MiMoError("key_storage_failed", 500) from exc

    def clear_key(self) -> None:
        try:
            self.secret_path.unlink(missing_ok=True)
        except OSError as exc:
            raise MiMoError("key_clear_failed", 500) from exc

    def get_key(self) -> str:
        if not _CRYPT_UNPROTECT_AVAILABLE:
            raise MiMoError("dpapi_unavailable", 500)
        try:
            protected = self.secret_path.read_bytes()
        except FileNotFoundError as exc:
            raise MiMoError("key_missing", 409) from exc
        except OSError as exc:
            raise MiMoError("key_read_failed", 500) from exc
        try:
            return _dpapi_unprotect(protected).decode("utf-8")
        except Exception as exc:
            if isinstance(exc, MiMoError):
                raise
            raise MiMoError("key_decrypt_failed", 500) from exc


_CRYPT32 = ctypes.WinDLL("crypt32", use_last_error=True) if os.name == "nt" else None
_CRYPT_UNPROTECT_DATA = (
    getattr(_CRYPT32, "CryptUnprotectData") if _CRYPT32 is not None else None
)
_CRYPT_PROTECT_DATA = (
    getattr(_CRYPT32, "CryptProtectData") if _CRYPT32 is not None else None
)

_CRYPT_PROTECT_AVAILABLE = bool(_CRYPT_PROTECT_DATA)
_CRYPT_UNPROTECT_AVAILABLE = bool(_CRYPT_UNPROTECT_DATA)

if _CRYPT_UNPROTECT_DATA is not None:
    _CRYPT_UNPROTECT_DATA.argtypes = [
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(_Blob),
    ]
    _CRYPT_UNPROTECT_DATA.restype = wintypes.BOOL
if _CRYPT_PROTECT_DATA is not None:
    _CRYPT_PROTECT_DATA.argtypes = [
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(_Blob),
    ]
    _CRYPT_PROTECT_DATA.restype = wintypes.BOOL


def _blob_from_bytes(data: bytes) -> tuple[_Blob, ctypes.Array]:
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))), buffer


def _free_blob(blob: _Blob) -> None:
    if blob.pbData:
        ctypes.windll.kernel32.LocalFree(blob.pbData)


def _bytes_from_blob(blob: _Blob) -> bytes:
    if not blob.pbData:
        return b""
    return ctypes.string_at(blob.pbData, blob.cbData)


def _dpapi_protect(data: bytes) -> bytes:
    input_blob, input_buffer = _blob_from_bytes(data)
    output_blob = _Blob()
    if not _CRYPT_PROTECT_DATA(
        ctypes.byref(input_blob),
        None,
        None,
        ctypes.byref(output_blob),
        0,
        None,
        ctypes.byref(output_blob),
    ):
        raise MiMoError("dpapi_protect_failed", 500)
    try:
        return _bytes_from_blob(output_blob)
    finally:
        _free_blob(output_blob)


def _dpapi_unprotect(data: bytes) -> bytes:
    input_blob, input_buffer = _blob_from_bytes(data)
    output_blob = _Blob()
    if not _CRYPT_UNPROTECT_DATA(
        ctypes.byref(input_blob),
        None,
        None,
        ctypes.byref(output_blob),
        0,
        None,
        ctypes.byref(output_blob),
    ):
        raise MiMoError("dpapi_unprotect_failed", 500)
    try:
        return _bytes_from_blob(output_blob)
    finally:
        _free_blob(output_blob)


def _encoded_audio(payload: dict[str, Any]) -> bytes:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise MiMoError("invalid_upstream_response", 502)
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    audio = message.get("audio") if isinstance(message, dict) else None
    data = audio.get("data") if isinstance(audio, dict) else None
    if not isinstance(data, str) or not data:
        raise MiMoError("invalid_upstream_response", 502)
    try:
        decoded = base64.b64decode(data, validate=True)
    except (ValueError, TypeError) as exc:
        raise MiMoError("invalid_upstream_audio", 502) from exc
    if not decoded or len(decoded) > MAX_AUDIO_BYTES:
        raise MiMoError("invalid_upstream_audio", 502)
    return decoded


def synthesize_speech(text: str, settings: MiMoSettings) -> bytes:
    clean = str(text or "").strip()
    if not clean:
        raise MiMoError("text_required", 400)
    if len(clean) > MAX_SPEECH_TEXT:
        raise MiMoError("text_too_long", 400)
    key = settings.get_key()
    if not key:
        raise MiMoError("key_missing", 409)
    payload = {
        "model": MIMO_MODEL,
        "messages": [{"role": "assistant", "content": clean}],
        "audio": {"format": MIMO_FORMAT, "voice": MIMO_VOICE},
    }
    request = urllib.request.Request(
        MIMO_API_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT)) as response:
            raw = response.read(MAX_AUDIO_BYTES + 1)
            if len(raw) > MAX_AUDIO_BYTES:
                raise MiMoError("invalid_upstream_audio", 502)
            upstream = json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise MiMoError("upstream_failed", 502) from exc
    except urllib.error.URLError as exc:
        raise MiMoError("upstream_unreachable", 502) from exc
    except TimeoutError as exc:
        raise MiMoError("upstream_timeout", 504) from exc
    except (ValueError, UnicodeDecodeError) as exc:
        raise MiMoError("invalid_upstream_response", 502) from exc
    if not isinstance(upstream, dict):
        raise MiMoError("invalid_upstream_response", 502)
    return _encoded_audio(upstream)
