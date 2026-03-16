"""Download endpoints for model files (Hugging Face, Civitai, direct URLs)."""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

DEFAULT_DOWNLOAD_SOURCES = {
    # "z-image-turbo": {
    #     "label": "Z-Image Turbo (GGUF)",
    #     "repo": "leejet/Z-Image-Turbo-GGUF",
    #     "target_dir": "models/unet",
    #     "extensions": [".gguf"],
    #     "recommended": ["Q4_0", "Q3_K", "Q2_K"],
    # },
    "qwen3-4b-instruct": {
        "label": "Qwen3-4B Instruct (GGUF)",
        "repo": "unsloth/Qwen3-4B-Instruct-2507-GGUF",
        "target_dir": "models/text-encoder",
        "extensions": [".gguf"],
        "recommended": ["Q4_K_M", "Q5_K_M", "Q6_K"],
    },
    "z-image-turbo-vae": {
        "label": "Z-Image Turbo VAE",
        "repo": "Tongyi-MAI/Z-Image-Turbo",
        "target_dir": "models/vae",
        "extensions": [".safetensors", ".pt", ".pth"],
        "recommended": ["vae"],
        "aliases": {
            "diffusion_pytorch_model.safetensors": "z-image-turbo-vae.safetensors",
        },
    },
    "flux-vae": {
        "label": "Flux VAE",
        "repo": "black-forest-labs/FLUX.1-schnell",
        "target_dir": "models/vae",
        "extensions": [".safetensors", ".gguf", ".bin", ".pt", ".pth"],
        "recommended": ["vae"],
        "aliases": {
            "diffusion_pytorch_model.safetensors": "flux-vae.safetensors",
        },
    },
}

router = APIRouter(prefix="/api/downloads", tags=["downloads"])

ROOT_DIR: Optional[Path] = None
MODELS_ROOT: Optional[Path] = None
MODEL_DIRS: dict[str, Path] = {}
DOWNLOAD_SOURCES: dict[str, dict] = {}
DEFAULT_TARGET_ID = "stable-diffusion"
DEFAULT_TARGET_DIR: Optional[Path] = None

TERMINAL_STATUSES = {"completed", "error", "cancelled"}
MODEL_FILE_EXTS = (".safetensors", ".ckpt", ".gguf", ".bin", ".pt", ".pth")

DOWNLOAD_TASKS: dict = {}
DOWNLOAD_LOCK = threading.Lock()
SETTINGS_LOCK = threading.Lock()
SETTINGS_PATH: Optional[Path] = None

CIVITAI_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


class DownloadRequest(BaseModel):
    source_id: str
    filename: str
    token: Optional[str] = None
    method: Optional[str] = None


class UrlDownloadRequest(BaseModel):
    url: str
    target_dir: str = ""
    filename: Optional[str] = None
    headers: Optional[dict[str, str]] = None
    civitai_token: Optional[str] = None
    method: Optional[str] = None


class TaskActionRequest(BaseModel):
    task_id: str
    delete_temp: Optional[bool] = True


class DownloadSettingsRequest(BaseModel):
    civitai_token: Optional[str] = None
    hf_token: Optional[str] = None
    clear: Optional[bool] = False
    aria2_url: Optional[str] = None
    aria2_secret: Optional[str] = None


class Aria2TestRequest(BaseModel):
    aria2_url: Optional[str] = None
    aria2_secret: Optional[str] = None


class DeleteFileRequest(BaseModel):
    target_id: str
    relative_path: str


def init_downloads(
    root_dir: Path,
    model_dirs: dict[str, Path],
    sources: Optional[dict[str, dict]] = None,
) -> None:
    global ROOT_DIR, MODELS_ROOT, MODEL_DIRS, DOWNLOAD_SOURCES, DEFAULT_TARGET_DIR, SETTINGS_PATH
    ROOT_DIR = root_dir
    MODELS_ROOT = (root_dir / "models").resolve()
    MODEL_DIRS = {key: value.resolve() for key, value in model_dirs.items()}
    DOWNLOAD_SOURCES = sources or DEFAULT_DOWNLOAD_SOURCES
    DEFAULT_TARGET_DIR = MODEL_DIRS.get(DEFAULT_TARGET_ID) or MODELS_ROOT
    SETTINGS_PATH = ROOT_DIR / "download_settings.json"


def _require_setup() -> None:
    if ROOT_DIR is None or MODELS_ROOT is None:
        raise HTTPException(status_code=500, detail="Download service not initialized")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_settings() -> dict:
    _require_setup()
    path = SETTINGS_PATH
    if path is None or not path.exists():
        return {}
    try:
        with SETTINGS_LOCK:
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle) or {}
    except Exception:
        return {}


def _save_settings(data: dict) -> None:
    _require_setup()
    path = SETTINGS_PATH
    if path is None:
        return
    try:
        with SETTINGS_LOCK:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=True, indent=2)
    except Exception:
        return


def _get_civitai_token() -> str:
    settings = _load_settings()
    token = str(settings.get("civitai_token") or "").strip()
    return token


def _set_civitai_token(token: str) -> None:
    settings = _load_settings()
    token = str(token or "").strip()
    if token:
        settings["civitai_token"] = token
    else:
        settings.pop("civitai_token", None)
    _save_settings(settings)


def _clear_civitai_token() -> None:
    settings = _load_settings()
    settings.pop("civitai_token", None)
    _save_settings(settings)


def _get_hf_token() -> str:
    settings = _load_settings()
    token = str(settings.get("hf_token") or "").strip()
    return token


def _set_hf_token(token: str) -> None:
    settings = _load_settings()
    token = str(token or "").strip()
    if token:
        settings["hf_token"] = token
    else:
        settings.pop("hf_token", None)
    _save_settings(settings)


def _clear_hf_token() -> None:
    settings = _load_settings()
    settings.pop("hf_token", None)
    _save_settings(settings)


_CIVITAI_API_DOWNLOAD_PATH = re.compile(r"^/api/download/models/\d+/?$", re.IGNORECASE)


def _get_aria2_settings() -> tuple[str, str]:
    settings = _load_settings()
    url = str(settings.get("aria2_url") or "").strip()
    secret = str(settings.get("aria2_secret") or "").strip()
    return url, secret


def _set_aria2_settings(url: str, secret: str) -> None:
    settings = _load_settings()
    if url:
        settings["aria2_url"] = url
    else:
        settings.pop("aria2_url", None)
    settings["aria2_secret"] = secret
    _save_settings(settings)


def _aria2_enabled() -> bool:
    url, _ = _get_aria2_settings()
    return bool(url)


def _aria2_params(secret: str, params: list) -> list:
    if secret:
        return [f"token:{secret}", *params]
    return params


def _aria2_rpc(url: str, method: str, params: list, timeout: int = 8):
    payload = {
        "jsonrpc": "2.0",
        "id": uuid.uuid4().hex[:8],
        "method": method,
        "params": params,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if "error" in body:
        raise RuntimeError(body["error"].get("message") or "aria2 error")
    return body.get("result")


def _aria2_add_uri(url: str, secret: str, uri: str, options: dict) -> str:
    params = _aria2_params(secret, [[uri], options])
    return str(_aria2_rpc(url, "aria2.addUri", params))


def _aria2_tell_status(url: str, secret: str, gid: str) -> dict:
    keys = [
        "status",
        "totalLength",
        "completedLength",
        "downloadSpeed",
        "errorMessage",
        "files",
    ]
    params = _aria2_params(secret, [gid, keys])
    result = _aria2_rpc(url, "aria2.tellStatus", params)
    return result or {}


def _aria2_pause(url: str, secret: str, gid: str) -> None:
    _aria2_rpc(url, "aria2.pause", _aria2_params(secret, [gid]))


def _aria2_resume(url: str, secret: str, gid: str) -> None:
    _aria2_rpc(url, "aria2.unpause", _aria2_params(secret, [gid]))


def _aria2_remove(url: str, secret: str, gid: str) -> None:
    try:
        _aria2_rpc(url, "aria2.remove", _aria2_params(secret, [gid]))
    except Exception:
        pass
    try:
        _aria2_rpc(url, "aria2.removeDownloadResult", _aria2_params(secret, [gid]))
    except Exception:
        pass


def _is_civitai_url(uri: str) -> bool:
    try:
        host = (urllib.parse.urlparse(uri).netloc or "").lower()
        return "civitai.com" in host
    except Exception:
        return False


def _is_civitai_api_download_url(uri: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(str(uri or "").strip())
    except Exception:
        return False
    host = (parsed.netloc or "").lower()
    if "civitai.com" not in host:
        return False
    return bool(_CIVITAI_API_DOWNLOAD_PATH.match(parsed.path or ""))


def _is_hf_url(uri: str) -> bool:
    try:
        host = (urllib.parse.urlparse(uri).netloc or "").lower()
        return "huggingface.co" in host or host.endswith("hf.co")
    except Exception:
        return False


def _inject_civitai_token(uri: str, civitai_token: str) -> str:
    if not _is_civitai_url(uri):
        return uri
    token = (civitai_token or "").strip()
    parsed = urllib.parse.urlparse(uri)
    query = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))
    if token:
        query["token"] = token
    if _CIVITAI_API_DOWNLOAD_PATH.match(parsed.path or ""):
        ordered = [
            ("type", "Model"),
            ("format", "SafeTensor"),
        ]
        token_value = str(query.get("token") or "").strip()
        if token_value:
            ordered.append(("token", token_value))
        query = dict(ordered)
    return urllib.parse.urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            urllib.parse.urlencode(query),
            parsed.fragment,
        )
    )


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def http_error_301(self, req, fp, code, msg, headers):
        return fp

    def http_error_302(self, req, fp, code, msg, headers):
        return fp

    def http_error_303(self, req, fp, code, msg, headers):
        return fp

    def http_error_307(self, req, fp, code, msg, headers):
        return fp

    def http_error_308(self, req, fp, code, msg, headers):
        return fp


def _resolve_civitai_download_uri(uri: str, headers: Optional[dict] = None) -> str:
    download_uri = str(uri or "").strip()
    if not _is_civitai_api_download_url(download_uri):
        return download_uri

    merged_headers = _ensure_user_agent(headers, download_uri)
    try:
        req = urllib.request.Request(
            download_uri,
            headers=_build_headers(merged_headers),
            method="GET",
        )
        opener = urllib.request.build_opener(_NoRedirectHandler())
        with opener.open(req, timeout=15) as resp:
            code = getattr(resp, "status", None) or resp.getcode()
            if code in (301, 302, 303, 307, 308):
                location = str(resp.headers.get("Location") or "").strip()
                if location:
                    return urllib.parse.urljoin(download_uri, location)
    except Exception:
        return download_uri
    return download_uri


def _ensure_user_agent(headers: Optional[dict], url: str) -> dict:
    merged = {k: v for k, v in (headers or {}).items() if k and v}
    has_ua = any(str(k).lower() == "user-agent" for k in merged.keys())
    if _is_civitai_url(url) and not has_ua:
        merged["User-Agent"] = CIVITAI_UA
    return merged


def _sanitize_filename(name: str) -> str:
    normalized = name.replace("\\", "/")
    return normalized.split("/")[-1]


def _source_aliases(source: dict) -> dict[str, str]:
    aliases = source.get("aliases") or {}
    if not isinstance(aliases, dict):
        return {}
    cleaned: dict[str, str] = {}
    for key, value in aliases.items():
        if not key or not value:
            continue
        cleaned[str(key)] = str(value)
    return cleaned


def _resolve_alias(aliases: dict[str, str], remote_name: str) -> str:
    if not aliases:
        return ""
    if remote_name in aliases:
        return aliases[remote_name]
    base = _sanitize_filename(remote_name)
    return aliases.get(base, "")


def _normalize_target_dir(value: str) -> Path:
    _require_setup()
    normalized = (value or "").strip().replace("\\", "/")
    if not normalized:
        return DEFAULT_TARGET_DIR or MODELS_ROOT  # type: ignore[return-value]
    normalized = normalized.lstrip("/")
    if not normalized.startswith("models/"):
        normalized = f"models/{normalized}"
    dest_dir = (ROOT_DIR / normalized).resolve()  # type: ignore[operator]
    try:
        dest_dir.relative_to(MODELS_ROOT)  # type: ignore[arg-type]
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Target directory must be under models/"
        )
    return dest_dir


def _resolve_target_dir(value: str) -> Path:
    if value and value in MODEL_DIRS:
        return MODEL_DIRS[value]
    return _normalize_target_dir(value)


def _target_id_from_dir(path: Path) -> str:
    for key, value in MODEL_DIRS.items():
        try:
            if value.resolve() == path.resolve():
                return key
        except Exception:
            continue
    return ""


def _sanitize_relpath(value: str) -> Path:
    normalized = (value or "").strip().replace("\\", "/").lstrip("/")
    if not normalized:
        raise HTTPException(status_code=400, detail="Filename is required")
    path = Path(normalized)
    if path.is_absolute() or ".." in path.parts:
        raise HTTPException(status_code=400, detail="Invalid filename")
    return path


def _build_headers(extra: Optional[dict] = None) -> dict:
    headers = {"User-Agent": "sd.cpp.studio"}
    if extra:
        headers.update({k: v for k, v in extra.items() if v})
    return headers


def _filename_from_content_disposition(value: str) -> Optional[str]:
    if not value:
        return None
    match = re.search(r"filename\\*=([^;]+)", value, flags=re.IGNORECASE)
    if match:
        encoded = match.group(1).strip().strip('"')
        if "''" in encoded:
            _, _, encoded = encoded.partition("''")
        return urllib.parse.unquote(encoded)
    match = re.search(r"filename=([^;]+)", value, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip().strip('"')
    return None


def _guess_filename(url: str, content_disposition: str, fallback: str) -> str:
    name = _filename_from_content_disposition(content_disposition)
    if name:
        return name
    url_name = _sanitize_filename(urllib.parse.urlparse(url).path)
    if url_name:
        return url_name
    return fallback


def _hf_list_files(repo_id: str, token: Optional[str] = None) -> list[str]:
    # Keep path separators unquoted so the Hugging Face API receives the repo id
    # in the form 'owner/repo'. Quoting with safe='/' preserves the '/'.
    url = f"https://huggingface.co/api/models/{urllib.parse.quote(repo_id, safe='/')}"
    headers = _build_headers({"Authorization": f"Bearer {token}"} if token else None)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    siblings = data.get("siblings", []) or []
    files = []
    for item in siblings:
        filename = item.get("rfilename")
        if filename:
            files.append(filename)
    return files


class _TaskCancelled(Exception):
    pass


def _temp_path(dest_path: Path) -> Path:
    suffix = dest_path.suffix
    if suffix:
        return dest_path.with_suffix(suffix + ".part")
    return dest_path.with_name(dest_path.name + ".part")


def _create_task(task_id: str, **fields) -> dict:
    now = _now_iso()
    task = {
        "id": task_id,
        "status": "queued",
        "downloaded": 0,
        "total": 0,
        "speed": 0,
        "path": "",
        "relative_path": "",
        "target_id": "",
        "url": "",
        "filename": "",
        "error": "",
        "method": "",
        "via": "",
        "aria2_gid": "",
        "fallback": False,
        "pause_requested": False,
        "cancel_requested": False,
        "delete_temp_on_cancel": False,
        "temp_path": "",
        "created_at": now,
        "updated_at": now,
    }
    task.update(fields)
    with DOWNLOAD_LOCK:
        DOWNLOAD_TASKS[task_id] = task
    return task


def _update_task(task_id: str, **fields) -> Optional[dict]:
    with DOWNLOAD_LOCK:
        task = DOWNLOAD_TASKS.get(task_id)
        if not task:
            return None
        task.update(fields)
        task["updated_at"] = _now_iso()
        return dict(task)


def _task_flags(task_id: str) -> tuple[bool, bool, bool]:
    with DOWNLOAD_LOCK:
        task = DOWNLOAD_TASKS.get(task_id) or {}
        paused = bool(task.get("pause_requested"))
        cancelled = bool(task.get("cancel_requested"))
        delete_temp = bool(task.get("delete_temp_on_cancel"))
    return paused, cancelled, delete_temp


def _record_progress(task_id: str, chunk_size: int) -> None:
    now = time.time()
    with DOWNLOAD_LOCK:
        task = DOWNLOAD_TASKS.get(task_id)
        if not task:
            return
        task["downloaded"] = int(task.get("downloaded", 0)) + int(chunk_size)
        last_ts = task.get("_last_ts", now)
        last_bytes = task.get("_last_bytes", task["downloaded"])
        if now - last_ts >= 0.5:
            elapsed = max(now - last_ts, 1e-6)
            task["speed"] = int((task["downloaded"] - last_bytes) / elapsed)
            task["_last_ts"] = now
            task["_last_bytes"] = task["downloaded"]
        task["updated_at"] = _now_iso()


def _fallback_to_builtin(
    task_id: str, url: str, dest_path: Path, headers: Optional[dict], method: str
) -> None:
    _update_task(
        task_id,
        status="queued",
        via="builtin",
        method=method,
        url=url,
        path=str(dest_path),
        relative_path=_relative_to_root(dest_path),
        filename=dest_path.name,
    )
    thread = threading.Thread(
        target=_start_download,
        args=(task_id, url, dest_path, headers),
        daemon=True,
    )
    thread.start()


def _fallback_to_builtin_dir(
    task_id: str,
    url: str,
    dest_dir: Path,
    filename_hint: Optional[str],
    headers: Optional[dict],
    method: str,
) -> None:
    _update_task(
        task_id,
        status="queued",
        via="builtin",
        method=method,
        url=url,
        path=str(dest_dir),
        relative_path=_relative_to_root(dest_dir),
        filename=str(filename_hint or "").strip(),
    )
    thread = threading.Thread(
        target=_start_download_to_dir,
        args=(task_id, url, dest_dir, filename_hint, headers),
        daemon=True,
    )
    thread.start()


def _start_download(
    task_id: str, url: str, dest_path: Path, headers: Optional[dict] = None
) -> None:
    temp_path = _temp_path(dest_path)
    _update_task(
        task_id,
        status="downloading",
        path=str(dest_path),
        relative_path=_relative_to_root(dest_path),
        temp_path=str(temp_path),
        url=url,
        filename=dest_path.name,
        error="",
    )
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        merged_headers = _ensure_user_agent(headers, url)
        req = urllib.request.Request(url, headers=_build_headers(merged_headers))
        with urllib.request.urlopen(req, timeout=30) as resp:
            total = int(resp.headers.get("Content-Length", "0") or "0")
            _update_task(task_id, total=total)
            with open(temp_path, "wb") as f:
                while True:
                    paused, cancelled, delete_temp = _task_flags(task_id)
                    if cancelled:
                        raise _TaskCancelled()
                    if paused:
                        _update_task(task_id, status="paused", speed=0)
                        time.sleep(0.25)
                        continue
                    if DOWNLOAD_TASKS.get(task_id, {}).get("status") != "downloading":
                        _update_task(task_id, status="downloading")

                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    _record_progress(task_id, len(chunk))

        os.replace(temp_path, dest_path)
        _update_task(task_id, status="completed", temp_path="", speed=0)
    except _TaskCancelled:
        _, _, delete_temp = _task_flags(task_id)
        if delete_temp:
            try:
                if temp_path.exists():
                    temp_path.unlink()
            except Exception:
                pass
        _update_task(task_id, status="cancelled", error="cancelled", speed=0)
    except Exception as exc:
        _update_task(task_id, status="error", error=str(exc), speed=0)


def _start_download_to_dir(
    task_id: str,
    url: str,
    dest_dir: Path,
    filename_hint: Optional[str] = None,
    headers: Optional[dict] = None,
) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    temp_path: Optional[Path] = None
    try:
        merged_headers = _ensure_user_agent(headers, url)
        req = urllib.request.Request(url, headers=_build_headers(merged_headers))
        with urllib.request.urlopen(req, timeout=30) as resp:
            total = int(resp.headers.get("Content-Length", "0") or "0")
            filename = filename_hint or ""
            if not filename:
                filename = _guess_filename(
                    url,
                    resp.headers.get("Content-Disposition", ""),
                    f"download-{task_id}",
                )
            relpath = _sanitize_relpath(filename)
            dest_path = (dest_dir / relpath).resolve()
            try:
                dest_path.relative_to(dest_dir.resolve())
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid filename")

            if dest_path.exists():
                _update_task(
                    task_id,
                    status="completed",
                    downloaded=dest_path.stat().st_size,
                    total=dest_path.stat().st_size,
                    path=str(dest_path),
                    relative_path=_relative_to_root(dest_path),
                    filename=dest_path.name,
                    error="",
                )
                return

            temp_path = _temp_path(dest_path)
            _update_task(
                task_id,
                status="downloading",
                downloaded=0,
                total=total,
                path=str(dest_path),
                relative_path=_relative_to_root(dest_path),
                temp_path=str(temp_path),
                filename=dest_path.name,
                url=url,
                error="",
            )
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            with open(temp_path, "wb") as f:
                while True:
                    paused, cancelled, delete_temp = _task_flags(task_id)
                    if cancelled:
                        raise _TaskCancelled()
                    if paused:
                        _update_task(task_id, status="paused", speed=0)
                        time.sleep(0.25)
                        continue
                    if DOWNLOAD_TASKS.get(task_id, {}).get("status") != "downloading":
                        _update_task(task_id, status="downloading")

                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    _record_progress(task_id, len(chunk))

        os.replace(temp_path, dest_path)
        _update_task(task_id, status="completed", temp_path="", speed=0)
    except _TaskCancelled:
        _, _, delete_temp = _task_flags(task_id)
        if delete_temp:
            try:
                if temp_path and temp_path.exists():
                    temp_path.unlink()
            except Exception:
                pass
        _update_task(task_id, status="cancelled", error="cancelled", speed=0)
    except Exception as exc:
        _update_task(task_id, status="error", error=str(exc), speed=0)


def _queue_download(
    url: str,
    dest_path: Path,
    headers: Optional[dict] = None,
    *,
    method: str = "builtin",
    via: str = "builtin",
) -> str:
    task_id = uuid.uuid4().hex[:12]
    if dest_path.exists():
        _create_task(
            task_id,
            status="completed",
            downloaded=dest_path.stat().st_size,
            total=dest_path.stat().st_size,
            path=str(dest_path),
            relative_path=_relative_to_root(dest_path),
            filename=dest_path.name,
            url=url,
            error="",
            method=method,
            via=via,
        )
        return task_id

    _create_task(
        task_id,
        status="queued",
        path=str(dest_path),
        relative_path=_relative_to_root(dest_path),
        filename=dest_path.name,
        url=url,
        error="",
        method=method,
        via=via,
    )

    thread = threading.Thread(
        target=_start_download,
        args=(task_id, url, dest_path, headers),
        daemon=True,
    )
    thread.start()
    return task_id


def _queue_download_to_dir(
    url: str,
    dest_dir: Path,
    filename_hint: Optional[str] = None,
    headers: Optional[dict] = None,
    *,
    method: str = "builtin",
    via: str = "builtin",
) -> str:
    if filename_hint:
        relpath = _sanitize_relpath(filename_hint)
        dest_hint = (dest_dir / relpath).resolve()
        try:
            dest_hint.relative_to(dest_dir.resolve())
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid filename")
        if dest_hint.exists():
            task_id = uuid.uuid4().hex[:12]
            _create_task(
                task_id,
                status="completed",
                downloaded=dest_hint.stat().st_size,
                total=dest_hint.stat().st_size,
                path=str(dest_hint),
                relative_path=_relative_to_root(dest_hint),
                filename=dest_hint.name,
                url=url,
                error="",
                method=method,
                via=via,
            )
            return task_id

    task_id = uuid.uuid4().hex[:12]
    _create_task(
        task_id,
        status="queued",
        path=str(dest_dir),
        relative_path=_relative_to_root(dest_dir),
        url=url,
        error="",
        method=method,
        via=via,
    )
    thread = threading.Thread(
        target=_start_download_to_dir,
        args=(task_id, url, dest_dir, filename_hint, headers),
        daemon=True,
    )
    thread.start()
    return task_id


def _title_from_id(value: str) -> str:
    return value.replace("-", " ").replace("_", " ").title()


def _relative_to_root(path: Path) -> str:
    _require_setup()
    try:
        return str(path.resolve().relative_to(ROOT_DIR)).replace("\\", "/")  # type: ignore[arg-type]
    except Exception:
        return str(path)


def _list_local_files(target_dir: Path) -> list[dict]:
    items: list[dict] = []
    try:
        base = target_dir.resolve()
    except Exception:
        return items
    if not base.exists():
        return items
    for root, _, names in os.walk(base):
        for name in names:
            lower_name = name.lower()
            if MODEL_FILE_EXTS and not lower_name.endswith(MODEL_FILE_EXTS):
                continue
            full_path = Path(root) / name
            try:
                rel = full_path.resolve().relative_to(base).as_posix()
            except Exception:
                continue
            try:
                stat = full_path.stat()
                size = int(stat.st_size)
                modified_at = datetime.fromtimestamp(
                    stat.st_mtime, tz=timezone.utc
                ).isoformat()
            except Exception:
                size = 0
                modified_at = _now_iso()
            items.append(
                {
                    "name": name,
                    "relative_path": rel,
                    "full_path": str(full_path),
                    "size": size,
                    "modified_at": modified_at,
                }
            )
    items.sort(key=lambda item: item.get("modified_at", ""), reverse=True)
    return items


def _resolve_file_in_dir(target_dir: Path, relative_path: str) -> Path:
    rel = str(relative_path or "").replace("\\", "/").lstrip("/")
    if not rel:
        raise HTTPException(status_code=400, detail="relative_path is required")
    candidate = (target_dir / rel).resolve()
    try:
        candidate.relative_to(target_dir.resolve())
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid file path")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return candidate


def _public_task(task: dict) -> dict:
    return {k: v for k, v in task.items() if not str(k).startswith("_")}


def _normalize_method(value: Optional[str]) -> str:
    method = str(value or "").strip().lower() or "auto"
    if method not in {"auto", "aria2", "builtin"}:
        return "auto"
    return method


def _resolve_effective_method(method: str) -> str:
    if method == "auto":
        return "aria2" if _aria2_enabled() else "builtin"
    return method


def _sync_aria2_task(task: dict) -> dict:
    url, secret = _get_aria2_settings()
    gid = str(task.get("aria2_gid") or "").strip()
    if not url or not gid:
        return task
    try:
        status = _aria2_tell_status(url, secret, gid)
    except Exception:
        return task

    aria2_status = str(status.get("status") or "").lower()
    mapping = {
        "active": "downloading",
        "waiting": "queued",
        "paused": "paused",
        "error": "error",
        "complete": "completed",
        "removed": "cancelled",
    }
    local_status = mapping.get(aria2_status, task.get("status") or "queued")
    total = int(status.get("totalLength") or 0)
    completed = int(status.get("completedLength") or 0)
    speed = int(status.get("downloadSpeed") or 0)
    error = str(status.get("errorMessage") or "")

    updates = {
        "status": local_status,
        "total": total,
        "downloaded": completed,
        "speed": speed,
        "error": error,
    }
    files = status.get("files") or []
    if isinstance(files, list) and files:
        path = files[0].get("path")
        if path:
            updates["path"] = path
            updates["relative_path"] = _relative_to_root(Path(path))
            updates["filename"] = Path(path).name

    updated = _update_task(task["id"], **updates)
    return updated or task


@router.get("")
async def list_download_sources():
    _require_setup()
    sources = []
    for source_id, data in DOWNLOAD_SOURCES.items():
        sources.append(
            {
                "id": source_id,
                "label": data["label"],
                "repo": data["repo"],
                "target_dir": data["target_dir"],
                "recommended": data.get("recommended", []),
            }
        )
    return {"sources": sources}


@router.get("/targets")
async def list_download_targets():
    _require_setup()
    targets = []
    for key, path in MODEL_DIRS.items():
        targets.append(
            {
                "id": key,
                "label": _title_from_id(key),
                "path": _relative_to_root(path),
            }
        )
    targets.sort(key=lambda item: item["label"])
    default_id = (
        DEFAULT_TARGET_ID
        if DEFAULT_TARGET_ID in MODEL_DIRS
        else (targets[0]["id"] if targets else "")
    )
    return {"targets": targets, "default_id": default_id}


@router.get("/settings")
async def download_settings():
    token = _get_civitai_token()
    hf_token = _get_hf_token()
    aria2_url, aria2_secret = _get_aria2_settings()
    return {
        "civitai_token": token,
        "has_civitai_token": bool(token),
        "hf_token": hf_token,
        "has_hf_token": bool(hf_token),
        "aria2_url": aria2_url,
        "aria2_secret": aria2_secret,
        "has_aria2": bool(aria2_url),
    }


@router.post("/settings")
async def update_download_settings(request: DownloadSettingsRequest):
    if request.clear:
        _clear_civitai_token()
        _clear_hf_token()
    if request.civitai_token is not None:
        _set_civitai_token(request.civitai_token)
    if request.hf_token is not None:
        _set_hf_token(request.hf_token)
    aria2_url = str(request.aria2_url or "").strip()
    aria2_secret = str(request.aria2_secret or "").strip()
    if request.aria2_url is not None or request.aria2_secret is not None:
        _set_aria2_settings(aria2_url, aria2_secret)
    else:
        aria2_url, aria2_secret = _get_aria2_settings()
    current = _get_civitai_token()
    current_hf = _get_hf_token()
    return {
        "civitai_token": current,
        "has_civitai_token": bool(current),
        "hf_token": current_hf,
        "has_hf_token": bool(current_hf),
        "aria2_url": aria2_url,
        "aria2_secret": aria2_secret,
        "has_aria2": bool(aria2_url),
    }


@router.post("/aria2/test")
async def test_aria2_connection(request: Aria2TestRequest):
    url = str(request.aria2_url or "").strip()
    secret = str(request.aria2_secret or "").strip()
    saved_url, saved_secret = _get_aria2_settings()
    if not url:
        url = saved_url
    if request.aria2_secret is None:
        secret = saved_secret
    if not url:
        raise HTTPException(status_code=400, detail="aria2_url is required")
    try:
        result = _aria2_rpc(url, "aria2.getVersion", _aria2_params(secret, []))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to connect to aria2: {exc}")
    return {"ok": True, "version": result}


@router.get("/{source_id}/files")
async def list_download_files(source_id: str, token: Optional[str] = None):
    _require_setup()
    source = DOWNLOAD_SOURCES.get(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Unknown download source")
    aliases = _source_aliases(source)
    try:
        hf_token = str(token or "").strip() or _get_hf_token()
        files = _hf_list_files(source["repo"], hf_token or None)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch file list: {exc}")

    extensions = tuple(ext.lower() for ext in source.get("extensions", []))
    recommended_tokens = [token.lower() for token in source.get("recommended", [])]
    filtered = []
    for name in files:
        if extensions and not name.lower().endswith(extensions):
            continue
        is_recommended = any(token in name.lower() for token in recommended_tokens)
        alias = _resolve_alias(aliases, name)
        display_name = alias or name
        filtered.append(
            {
                "name": name,
                "display_name": display_name,
                "recommended": is_recommended,
            }
        )
    return {"files": filtered}


@router.post("")
async def start_download(request: DownloadRequest):
    _require_setup()
    source = DOWNLOAD_SOURCES.get(request.source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Unknown download source")

    filename_remote = request.filename.strip().lstrip("/")
    if not filename_remote:
        raise HTTPException(status_code=400, detail="Filename is required")

    extensions = tuple(ext.lower() for ext in source.get("extensions", []))
    if extensions and not filename_remote.lower().endswith(extensions):
        raise HTTPException(
            status_code=400, detail="File extension not allowed for this source"
        )

    aliases = _source_aliases(source)
    alias_name = _resolve_alias(aliases, filename_remote)
    filename_local = _sanitize_filename(alias_name or filename_remote)
    dest_dir = _normalize_target_dir(source["target_dir"])
    dest = dest_dir / filename_local

    url = f"https://huggingface.co/{source['repo']}/resolve/main/{filename_remote}"
    hf_token = str(request.token or "").strip()
    if hf_token:
        _set_hf_token(hf_token)
    else:
        hf_token = _get_hf_token()
    headers = {"Authorization": f"Bearer {hf_token}"} if hf_token else None

    method = _normalize_method(request.method)
    effective_method = _resolve_effective_method(method)
    task_id: str
    if effective_method == "aria2":
        aria2_url, aria2_secret = _get_aria2_settings()
        if not aria2_url:
            raise HTTPException(status_code=400, detail="aria2 is not configured")
        if dest.exists():
            task_id = uuid.uuid4().hex[:12]
            _create_task(
                task_id,
                status="completed",
                downloaded=dest.stat().st_size,
                total=dest.stat().st_size,
                path=str(dest),
                relative_path=_relative_to_root(dest),
                filename=filename_local,
                url=url,
                method=method,
                via="aria2",
            )
            target_id = _target_id_from_dir(dest_dir)
            if target_id:
                _update_task(task_id, target_id=target_id)
            return {"task_id": task_id}
        merged_headers = _ensure_user_agent(headers, url)
        header_list = (
            [f"{k}: {v}" for k, v in merged_headers.items()] if merged_headers else []
        )
        options = {
            "dir": str(dest_dir),
            "out": filename_local,
        }
        if header_list:
            options["header"] = header_list
        task_id = uuid.uuid4().hex[:12]
        _create_task(
            task_id,
            status="queued",
            path=str(dest),
            relative_path=_relative_to_root(dest),
            filename=filename_local,
            url=url,
            method=method,
            via="aria2",
        )
        try:
            gid = _aria2_add_uri(aria2_url, aria2_secret, url, options)
            _update_task(task_id, aria2_gid=gid)
        except Exception as exc:
            if method == "auto":
                _update_task(task_id, fallback=True, error=str(exc))
                _fallback_to_builtin(task_id, url, dest, headers, method)
            else:
                _update_task(task_id, status="error", error=str(exc))
                raise
    else:
        task_id = _queue_download(url, dest, headers, method=method, via="builtin")
    target_id = _target_id_from_dir(dest_dir)
    if target_id:
        _update_task(task_id, target_id=target_id)
    return {"task_id": task_id}


@router.post("/url")
async def start_url_download(request: UrlDownloadRequest):
    _require_setup()
    url = (request.url or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="URL must be http or https")

    dest_dir = _resolve_target_dir(request.target_dir)
    filename_hint = (request.filename or "").strip() or None
    headers = {str(k): str(v) for k, v in (request.headers or {}).items() if k and v}
    civitai_token = (request.civitai_token or "").strip()
    if civitai_token:
        _set_civitai_token(civitai_token)
    else:
        civitai_token = _get_civitai_token()
    effective_url = _inject_civitai_token(url, civitai_token)
    if civitai_token and _is_civitai_url(effective_url):
        has_auth = any(str(k).lower() == "authorization" for k in headers.keys())
        if not has_auth:
            headers["Authorization"] = f"Bearer {civitai_token}"

    hf_token = _get_hf_token()
    if hf_token and _is_hf_url(effective_url):
        has_auth = any(str(k).lower() == "authorization" for k in headers.keys())
        if not has_auth:
            headers["Authorization"] = f"Bearer {hf_token}"

    method = _normalize_method(request.method)
    effective_method = _resolve_effective_method(method)
    if effective_method == "aria2":
        aria2_url, aria2_secret = _get_aria2_settings()
        if not aria2_url:
            raise HTTPException(status_code=400, detail="aria2 is not configured")
        merged_headers = _ensure_user_agent(headers, effective_url)
        header_list = (
            [f"{k}: {v}" for k, v in merged_headers.items()] if merged_headers else []
        )
        resolved_url = _resolve_civitai_download_uri(effective_url, merged_headers)

        use_out = bool(filename_hint)
        task_id = uuid.uuid4().hex[:12]
        if use_out:
            filename = _sanitize_relpath(filename_hint or "")
            dest = (dest_dir / filename).resolve()
            try:
                dest.relative_to(dest_dir.resolve())
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid filename")
            if dest.exists():
                _create_task(
                    task_id,
                    status="completed",
                    downloaded=dest.stat().st_size,
                    total=dest.stat().st_size,
                    path=str(dest),
                    relative_path=_relative_to_root(dest),
                    filename=dest.name,
                    url=effective_url,
                    method=method,
                    via="aria2",
                )
                target_id = _target_id_from_dir(dest_dir)
                if target_id:
                    _update_task(task_id, target_id=target_id)
                return {"task_id": task_id}
            _create_task(
                task_id,
                status="queued",
                path=str(dest),
                relative_path=_relative_to_root(dest),
                filename=dest.name,
                url=effective_url,
                method=method,
                via="aria2",
            )
            options = {"dir": str(dest_dir), "out": dest.name}
        else:
            _create_task(
                task_id,
                status="queued",
                path=str(dest_dir),
                relative_path=_relative_to_root(dest_dir),
                filename="",
                url=effective_url,
                method=method,
                via="aria2",
            )
            options = {"dir": str(dest_dir)}

        if header_list:
            options["header"] = header_list
        try:
            gid = _aria2_add_uri(aria2_url, aria2_secret, resolved_url, options)
            _update_task(task_id, aria2_gid=gid)
        except Exception as exc:
            if method == "auto":
                _update_task(task_id, fallback=True, error=str(exc))
                _fallback_to_builtin_dir(
                    task_id, effective_url, dest_dir, filename_hint, headers, method
                )
            else:
                _update_task(task_id, status="error", error=str(exc))
                raise
    else:
        task_id = _queue_download_to_dir(
            effective_url,
            dest_dir,
            filename_hint,
            headers,
            method=method,
            via="builtin",
        )
    target_id = _target_id_from_dir(dest_dir)
    if target_id:
        _update_task(task_id, target_id=target_id)
    return {"task_id": task_id}


@router.get("/tasks")
async def list_download_tasks(include_finished: bool = True, limit: int = 200):
    with DOWNLOAD_LOCK:
        items = [dict(task) for task in DOWNLOAD_TASKS.values()]
    for idx, task in enumerate(items):
        if task.get("via") == "aria2" and task.get("status") not in TERMINAL_STATUSES:
            items[idx] = _sync_aria2_task(task)
    items = [_public_task(task) for task in items]
    if not include_finished:
        items = [task for task in items if task.get("status") not in TERMINAL_STATUSES]
    items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return {"tasks": items[: max(1, min(limit, 1000))]}


@router.post("/task/pause")
async def pause_download_task(request: TaskActionRequest):
    task_id = str(request.task_id or "").strip()
    if not task_id:
        raise HTTPException(status_code=400, detail="task_id is required")
    task = _update_task(task_id, pause_requested=True, status="paused")
    if not task:
        raise HTTPException(status_code=404, detail="Download task not found")
    if task.get("via") == "aria2" and task.get("aria2_gid"):
        aria2_url, aria2_secret = _get_aria2_settings()
        if aria2_url:
            try:
                _aria2_pause(aria2_url, aria2_secret, task["aria2_gid"])
            except Exception:
                pass
    return {"task": _public_task(task)}


@router.post("/task/resume")
async def resume_download_task(request: TaskActionRequest):
    task_id = str(request.task_id or "").strip()
    if not task_id:
        raise HTTPException(status_code=400, detail="task_id is required")
    task = _update_task(task_id, pause_requested=False, status="downloading")
    if not task:
        raise HTTPException(status_code=404, detail="Download task not found")
    if task.get("via") == "aria2" and task.get("aria2_gid"):
        aria2_url, aria2_secret = _get_aria2_settings()
        if aria2_url:
            try:
                _aria2_resume(aria2_url, aria2_secret, task["aria2_gid"])
            except Exception:
                pass
    return {"task": _public_task(task)}


@router.post("/task/cancel")
async def cancel_download_task(request: TaskActionRequest):
    task_id = str(request.task_id or "").strip()
    if not task_id:
        raise HTTPException(status_code=400, detail="task_id is required")
    delete_temp = bool(request.delete_temp if request.delete_temp is not None else True)
    task = _update_task(
        task_id,
        cancel_requested=True,
        delete_temp_on_cancel=delete_temp,
        status="cancelled",
    )
    if not task:
        raise HTTPException(status_code=404, detail="Download task not found")
    if task.get("via") == "aria2" and task.get("aria2_gid"):
        aria2_url, aria2_secret = _get_aria2_settings()
        if aria2_url:
            try:
                _aria2_remove(aria2_url, aria2_secret, task["aria2_gid"])
            except Exception:
                pass
    return {"task": _public_task(task)}


@router.get("/files")
async def list_downloaded_files(target_id: str):
    target_dir = _resolve_target_dir(target_id)
    items = _list_local_files(target_dir)
    return {"target_id": target_id, "items": items}


@router.post("/file/delete")
async def delete_downloaded_file(request: DeleteFileRequest):
    target_dir = _resolve_target_dir(request.target_id)
    file_path = _resolve_file_in_dir(target_dir, request.relative_path)
    try:
        file_path.unlink()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return {"removed": {"relative_path": request.relative_path}}


@router.get("/status/{task_id}")
async def download_status(task_id: str):
    with DOWNLOAD_LOCK:
        task = DOWNLOAD_TASKS.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Download task not found")
    task_copy = dict(task)
    if (
        task_copy.get("via") == "aria2"
        and task_copy.get("status") not in TERMINAL_STATUSES
    ):
        task_copy = _sync_aria2_task(task_copy)
    return _public_task(task_copy)
