"""sd.cpp.studio -- FastAPI backend for Stable Diffusion C++ WebUI."""

from asyncio.log import logger
import os
import sys
import json
import time
import threading
import subprocess
import uuid
import asyncio
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Optional

import yaml
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image

# ---------------------------------------------------------------------------
# Path setup -- must happen before importing the SD library
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
SERVER_DIR = Path(__file__).resolve().parent

# Point ctypes loader at the shared library
_config_path = ROOT_DIR / "config.yaml"
_cfg: dict = {}
if _config_path.exists():
    with open(_config_path, "r", encoding="utf-8") as f:
        _cfg = yaml.safe_load(f) or {}

_lib_rel = _cfg.get("library", {}).get("path", "server/stable-diffusion.cpp/stable-diffusion.dll")
_lib_abs = (ROOT_DIR / _lib_rel).resolve()
if _lib_abs.exists():
    os.environ["STABLE_DIFFUSION_CPP_LIB"] = str(_lib_abs)

# Ensure our server package is importable
sys.path.insert(0, str(SERVER_DIR))

from sd_service import SDService, image_to_data_uri  # noqa: E402
from plugin_base import PluginManager  # noqa: E402
import plugin_routes  # noqa: E402
import download_routes  # noqa: E402

# ---------------------------------------------------------------------------
# Application state
# ---------------------------------------------------------------------------
sd = SDService()


def _models_dir() -> Path:
    return ROOT_DIR / _cfg.get("models", {}).get("stable_diffusion_dir", "models/stable-diffusion")


def _vae_dir() -> Path:
    return ROOT_DIR / _cfg.get("models", {}).get("vae_dir", "models/vae")


def _lora_dir() -> Path:
    return ROOT_DIR / _cfg.get("models", {}).get("lora_dir", "models/lora")


def _unet_dir() -> Path:
    return ROOT_DIR / _cfg.get("models", {}).get("unet_dir", "models/unet")


def _text_encoder_dir() -> Path:
    return ROOT_DIR / _cfg.get("models", {}).get("text_encoder_dir", "models/text-encoder")


MODEL_EXTENSIONS = {".safetensors", ".ckpt", ".gguf", ".bin", ".pt", ".pth"}


def _scan_models(directory: Path) -> list[dict]:
    """Return list of model files found in *directory*."""
    if not directory.exists():
        return []
    items = []
    for p in sorted(directory.iterdir()):
        if p.is_file() and p.suffix.lower() in MODEL_EXTENSIONS:
            items.append({
                "name": p.stem,
                "path": str(p.relative_to(ROOT_DIR)).replace("\\", "/"),
                "size_mb": round(p.stat().st_size / 1048576, 1),
            })
    return items


def _normalize_config_path(value: str) -> str:
    if not value or value == "none":
        return ""
    try:
        path = Path(value)
    except Exception:
        return value
    if path.is_absolute():
        try:
            rel = path.resolve().relative_to(ROOT_DIR)
            return rel.as_posix()
        except Exception:
            return path.as_posix()
    return path.as_posix()


def _present_config(config: dict) -> dict:
    normalized: dict = {}
    for key, value in config.items():
        if isinstance(value, str) and (key.endswith("_path") or key.endswith("_dir")):
            normalized[key] = _normalize_config_path(value)
        else:
            normalized[key] = value
    return normalized


# Configure download routes.
download_routes.init_downloads(
    ROOT_DIR,
    {
        "stable-diffusion": _models_dir(),
        "unet": _unet_dir(),
        "vae": _vae_dir(),
        "text-encoder": _text_encoder_dir(),
        "lora": _lora_dir(),
    },
)


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize plugin system
    pm = PluginManager(
        plugins_dir=SERVER_DIR / "plugins",
        config_path=_config_path,
    )
    pm.discover()
    pm.load_configs()
    plugin_routes.plugin_manager = pm
    app.state.plugin_manager = pm

    # Mount plugin-provided routers
    for pname, plugin in pm.plugins.items():
        extra_router = plugin.get_router()
        if extra_router is not None:
            app.include_router(extra_router, prefix=f"/api/plugins/{pname}")

    yield
    sd.close()


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(title="sd.cpp.studio", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(plugin_routes.router)
app.include_router(download_routes.router)


# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
async def health():
    return {
        "status": "ok", 
        "model_loaded": sd.is_loaded,
        "current_config": _present_config(sd._current_config) if sd.is_loaded else {}
    }


@app.post("/api/restart")
async def restart_server():
    def _is_reload_mode() -> bool:
        if "--reload" in sys.argv:
            return True
        value = (os.environ.get("UVICORN_RELOAD") or "").lower()
        if value in {"1", "true", "yes"}:
            return True
        value = (os.environ.get("RUN_MAIN") or "").lower()
        return value in {"1", "true", "yes"}

    def _build_restart_args() -> list[str]:
        argv0 = sys.argv[0] or ""
        name = Path(argv0).name.lower()
        if name == "__main__.py" and Path(argv0).parent.name.lower() == "uvicorn":
            return [sys.executable, "-m", "uvicorn", *sys.argv[1:]]
        if name.startswith("uvicorn"):
            return [sys.executable, "-m", "uvicorn", *sys.argv[1:]]
        # Resolve to absolute path so the subprocess finds the script
        # regardless of its cwd.
        return [sys.executable, str(Path(argv0).resolve()), *sys.argv[1:]]

    def _restart():
        time.sleep(0.5)
        try:
            sd.close()
        finally:
            if _is_reload_mode():
                # Touch the script so the file-watcher reloader picks up
                # the change and restarts the server automatically.
                Path(__file__).touch()
                return

            try:
                args = _build_restart_args()
                env = os.environ.copy()
                env.setdefault("PYTHONNOUSERSITE", "1")
                env.pop("PYTHONPATH", None)
                popen_kwargs: dict = {
                    "cwd": str(SERVER_DIR),
                    "env": env,
                    "close_fds": True,
                }
                if os.name == "nt":
                    popen_kwargs["creationflags"] = (
                        subprocess.CREATE_NEW_PROCESS_GROUP
                    )
                subprocess.Popen(args, **popen_kwargs)
            finally:
                os._exit(0)

    threading.Thread(target=_restart, daemon=True).start()
    return {"status": "restarting"}


@app.get("/api/config")
async def get_config():
    defaults = _cfg.get("defaults", {})
    return {"config": defaults}


@app.get("/api/models")
async def list_models():
    sd_models = _scan_models(_models_dir())
    unets = _scan_models(_unet_dir())
    text_encoders = _scan_models(_text_encoder_dir())
    vaes = _scan_models(_vae_dir())
    loras = _scan_models(_lora_dir())
    return {
        "items": [m["path"] for m in sd_models],
        "models": sd_models,
        "unets": unets,
        "text_encoders": text_encoders,
        "vaes": vaes,
        "loras": loras,
    }


@app.post("/api/load")
async def load_model(
    model_path: str = Form(""),
    diffusion_model_path: str = Form(""),
    vae_path: str = Form(""),
    taesd_path: str = Form(""),
    lora_model_dir: str = Form(""),
    llm_path: str = Form(""),
):
    try:
        resolved_model = ""
        if model_path:
            p = ROOT_DIR / model_path
            resolved_model = str(p) if p.exists() else model_path

        resolved_diffusion = ""
        if diffusion_model_path:
            p = ROOT_DIR / diffusion_model_path
            resolved_diffusion = str(p) if p.exists() else diffusion_model_path

        resolved_vae = ""
        if vae_path:
            p = ROOT_DIR / vae_path
            resolved_vae = str(p) if p.exists() else vae_path

        resolved_llm = ""
        if llm_path:
            p = ROOT_DIR / llm_path
            resolved_llm = str(p) if p.exists() else llm_path

        params = {
            "model_path": resolved_model,
            "diffusion_model_path": resolved_diffusion,
            "vae_path": resolved_vae,
            "taesd_path": taesd_path,
            "lora_model_dir": lora_model_dir,
            "llm_path": resolved_llm,
        }
        sd.load_model(params)
        return {"status": "ok", "current_config": _present_config(sd._current_config)}
    except Exception as e:
        logger.error(f"Failed to load model: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/cancel")
async def cancel_generation():
    sd.cancel_generation()
    return {"status": "ok", "reload_required": True}

# ---------------------------------------------------------------------------
# SSE generation endpoint
# ---------------------------------------------------------------------------
@app.post("/api/generate")
async def generate(
    request: Request,
    prompt: str = Form(""),
    negative_prompt: str = Form(""),
    model_path: str = Form(""),
    diffusion_model_path: str = Form(""),
    vae_path: str = Form(""),
    taesd_path: str = Form(""),
    lora_model_dir: str = Form(""),
    llm_path: str = Form(""),
    width: int = Form(768),
    height: int = Form(768),
    steps: int = Form(25),
    cfg_scale: float = Form(7.0),
    guidance: float = Form(3.5),
    seed: int = Form(-1),
    sampler: str = Form("euler"),
    scheduler: str = Form("default"),
    strength: float = Form(0.75),
    batch_count: int = Form(1),
    clip_skip: int = Form(-1),
    vae_tiling: bool = Form(False),
    flash_attn: bool = Form(False),
    preview_method: str = Form("none"),
    preview_interval: int = Form(1),
    init_image: Optional[UploadFile] = File(None),
):
    if not prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt is required.")

    # Resolve model path relative to project root
    resolved_model = ""
    if model_path:
        p = ROOT_DIR / model_path
        if p.exists():
            resolved_model = str(p)
        else:
            resolved_model = model_path

    resolved_diffusion = ""
    if diffusion_model_path and diffusion_model_path != "none":
        p = ROOT_DIR / diffusion_model_path
        resolved_diffusion = str(p) if p.exists() else diffusion_model_path

    resolved_vae = ""
    if vae_path and vae_path != "none":
        p = ROOT_DIR / vae_path
        resolved_vae = str(p) if p.exists() else vae_path

    resolved_taesd = ""
    if taesd_path and taesd_path != "none":
        p = ROOT_DIR / taesd_path
        resolved_taesd = str(p) if p.exists() else taesd_path

    resolved_lora_dir = ""
    if lora_model_dir and lora_model_dir != "none":
        p = ROOT_DIR / lora_model_dir
        resolved_lora_dir = str(p) if p.exists() else lora_model_dir

    resolved_llm = ""
    if llm_path and llm_path != "none":
        p = ROOT_DIR / llm_path
        resolved_llm = str(p) if p.exists() else llm_path

    # Read optional init image
    pil_init: Optional[Image.Image] = None
    if init_image and init_image.filename:
        data = await init_image.read()
        if data:
            import io
            pil_init = Image.open(io.BytesIO(data)).convert("RGB")

    # Build params
    load_params = {
        "model_path": resolved_model,
        "diffusion_model_path": resolved_diffusion,
        "vae_path": resolved_vae,
        "taesd_path": resolved_taesd,
        "lora_model_dir": resolved_lora_dir,
        "llm_path": resolved_llm,
        "flash_attn": flash_attn,
    }

    gen_params: dict = {
        "prompt": prompt,
        "negative_prompt": negative_prompt,
        "width": width,
        "height": height,
        "cfg_scale": cfg_scale,
        "guidance": guidance,
        "sample_steps": steps,
        "sample_method": sampler,
        "scheduler": scheduler,
        "strength": strength,
        "seed": seed,
        "batch_count": batch_count,
        "clip_skip": clip_skip,
        "vae_tiling": vae_tiling,
        "preview_method": preview_method,
        "preview_interval": preview_interval,
    }

    if pil_init is not None:
        gen_params["init_image"] = pil_init

    # Only reload the model if any model-identity params are provided.
    # This keeps an already-loaded model across frontend refreshes.
    model_keys = (
        "model_path",
        "diffusion_model_path",
        "vae_path",
        "taesd_path",
        "lora_model_dir",
        "llm_path",
    )
    has_model_params = any(load_params.get(k) for k in model_keys)

    # -----------------------------------------------------------------------
    # SSE streaming response
    # -----------------------------------------------------------------------
    async def event_stream():
        loop = asyncio.get_event_loop()
        progress_queue: asyncio.Queue = asyncio.Queue()

        def on_progress(step: int, steps: int, time_s: float):
            loop.call_soon_threadsafe(
                progress_queue.put_nowait,
                ("progress", {"step": step, "steps": steps, "time": round(time_s, 2)}),
            )

        def on_preview(step: int, image_uri: str):
            if image_uri:
                loop.call_soon_threadsafe(
                    progress_queue.put_nowait,
                    ("preview", {"step": step, "image": image_uri}),
                )

        gen_params_with_cb = {**gen_params}

        def run_generation():
            try:
                if has_model_params:
                    sd.load_model(load_params)
                elif not sd.is_loaded:
                    raise RuntimeError("Model not loaded. Please select a model.")
                result = sd.generate(
                    gen_params_with_cb,
                    progress_callback=on_progress,
                    preview_callback=on_preview if preview_method != "none" else None,
                )
                loop.call_soon_threadsafe(progress_queue.put_nowait, ("done", result))
            except Exception as exc:
                loop.call_soon_threadsafe(
                    progress_queue.put_nowait,
                    ("error", str(exc)),
                )

        thread = asyncio.get_event_loop().run_in_executor(None, run_generation)

        while True:
            if await request.is_disconnected():
                sd.cancel_generation()
                break
            try:
                event_type, payload = await asyncio.wait_for(progress_queue.get(), timeout=0.2)
            except asyncio.TimeoutError:
                if await request.is_disconnected():
                    sd.cancel_generation()
                    break
                yield f":\n\n"  # keepalive comment
                continue

            if event_type == "progress":
                yield f"event: progress\ndata: {json.dumps(payload)}\n\n"

            elif event_type == "preview":
                yield f"event: preview\ndata: {json.dumps(payload)}\n\n"

            elif event_type == "done":
                images = payload
                results = []
                for i, img in enumerate(images):
                    result_id = uuid.uuid4().hex[:12]
                    actual_seed = gen_params.get("seed", -1)
                    if actual_seed >= 0 and len(images) > 1:
                        actual_seed += i
                    if isinstance(img, dict) and "image" in img:
                        image_uri = img.get("image")
                        width = img.get("width", 0)
                        height = img.get("height", 0)
                    else:
                        image_uri = image_to_data_uri(img, "PNG")
                        width = getattr(img, "width", 0)
                        height = getattr(img, "height", 0)
                    results.append({
                        "id": result_id,
                        "image": image_uri,
                        "width": width,
                        "height": height,
                        "seed": actual_seed,
                        "steps": gen_params.get("sample_steps", 25),
                        "sampler": gen_params.get("sample_method", "euler"),
                        "prompt": prompt,
                    })
                yield f"event: result\ndata: {json.dumps(results)}\n\n"
                # Fire plugin hooks in background
                _pm = request.app.state.plugin_manager
                _hook_results = list(results)
                _hook_params = dict(gen_params)
                threading.Thread(
                    target=_pm.fire_on_generation_complete,
                    args=(_hook_results, _hook_params),
                    daemon=True,
                ).start()
                break

            elif event_type == "error":
                yield f"event: error\ndata: {json.dumps({'message': payload})}\n\n"
                break

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# Serve frontend static files in production
# ---------------------------------------------------------------------------
_dist = ROOT_DIR / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="static")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    host = _cfg.get("server", {}).get("host", "0.0.0.0")
    port = _cfg.get("server", {}).get("port", 8000)
    uvicorn.run("app:app", host=host, port=port, reload=False)
