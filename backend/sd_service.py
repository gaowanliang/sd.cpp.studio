import io
import base64
import threading
import multiprocessing
import queue
import uuid
import time
from typing import Optional, Callable

from PIL import Image

from stable_diffusion_cpp_python import StableDiffusion

CONFIG_KEYS = (
    "model_path",
    "diffusion_model_path",
    "vae_path",
    "taesd_path",
    "lora_model_dir",
    "clip_l_path",
    "clip_g_path",
    "t5xxl_path",
    "llm_path",
    "control_net_path",
)

MODEL_ALLOWED_KEYS = {
    "model_path", "clip_l_path", "clip_g_path", "clip_vision_path",
    "t5xxl_path", "llm_path", "llm_vision_path",
    "diffusion_model_path", "vae_path", "taesd_path",
    "control_net_path", "lora_model_dir",
    "vae_decode_only", "n_threads",
    "wtype", "rng_type", "flash_attn", "diffusion_flash_attn",
    "offload_params_to_cpu", "keep_clip_on_cpu", "keep_vae_on_cpu",
}

GEN_ALLOWED_KEYS = {
    "prompt", "negative_prompt", "width", "height",
    "cfg_scale", "guidance", "sample_steps", "sample_method",
    "scheduler", "strength", "seed", "batch_count",
    "clip_skip", "eta",
    "vae_tiling",
    "preview_method", "preview_interval",
    "init_image",
}


def _config_key(params: dict) -> dict:
    """Extract model-identity fields that require reload if changed."""
    return {k: params.get(k, "") for k in CONFIG_KEYS}


def _build_model_kwargs(params: dict) -> dict:
    model_kwargs: dict = {}
    for k, v in params.items():
        if k in MODEL_ALLOWED_KEYS and v:
            model_kwargs[k] = v
    return model_kwargs


def _build_gen_kwargs(params: dict) -> dict:
    gen_kwargs: dict = {}
    for k, v in params.items():
        if k in GEN_ALLOWED_KEYS and v is not None:
            gen_kwargs[k] = v
    return gen_kwargs


def _queue_put(queue_obj: Optional[multiprocessing.Queue], payload):
    if queue_obj is None:
        return
    try:
        queue_obj.put_nowait(payload)
    except Exception:
        return


def _generation_worker(command_queue: multiprocessing.Queue, event_queue: multiprocessing.Queue):
    model: Optional[StableDiffusion] = None
    current_config: dict = {}

    while True:
        cmd = command_queue.get()
        cmd_type = cmd.get("type")
        request_id = cmd.get("request_id", "")

        if cmd_type == "shutdown":
            if model is not None:
                model.close()
            break

        if cmd_type == "load":
            params = cmd.get("params", {})
            try:
                key = _config_key(params)
                if model is not None and key == current_config:
                    _queue_put(event_queue, ("load_done", request_id, {"current_config": current_config}))
                    continue
                if model is not None:
                    model.close()
                    model = None
                model = StableDiffusion(**_build_model_kwargs(params))
                current_config = key
                _queue_put(event_queue, ("load_done", request_id, {"current_config": current_config}))
            except Exception as exc:
                current_config = {}
                model = None
                _queue_put(event_queue, ("load_error", request_id, str(exc)))
            continue

        if cmd_type == "generate":
            params = cmd.get("params", {})
            if model is None:
                _queue_put(event_queue, ("error", request_id, "Model not loaded. Please select a model."))
                continue

            gen_kwargs = _build_gen_kwargs(params)
            preview_mode = str(gen_kwargs.get("preview_method", "none")).lower()

            def on_progress(step: int, steps: int, time_s: float):
                _queue_put(
                    event_queue,
                    ("progress", request_id, {"step": step, "steps": steps, "time": round(time_s, 2)}),
                )

            def on_preview(step: int, images: list, is_noisy: bool):
                if not images:
                    return
                uri = image_to_data_uri(images[0], "JPEG")
                _queue_put(event_queue, ("preview", request_id, {"step": step, "image": uri}))

            try:
                images = model.generate_image(
                    **gen_kwargs,
                    progress_callback=on_progress,
                    preview_callback=on_preview if preview_mode != "none" else None,
                )
                payload = [
                    {
                        "image": image_to_data_uri(img, "PNG"),
                        "width": img.width,
                        "height": img.height,
                    }
                    for img in images
                ]
                _queue_put(event_queue, ("done", request_id, payload))
            except Exception as exc:
                _queue_put(event_queue, ("error", request_id, str(exc)))
            continue


class SDService:
    """Manages the StableDiffusion model lifecycle and generation."""

    def __init__(self):
        self._current_config: dict = {}
        self._state_lock = threading.Lock()
        self._generation_lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._process: Optional[multiprocessing.Process] = None
        self._command_queue: Optional[multiprocessing.Queue] = None
        self._event_queue: Optional[multiprocessing.Queue] = None
        self._event_buffer: dict[str, list[tuple[str, object]]] = {}
        self._mp_ctx = multiprocessing.get_context("spawn")
        self._is_loaded = False

    @property
    def is_loaded(self) -> bool:
        with self._state_lock:
            if self._process is not None and not self._process.is_alive():
                self._mark_unloaded_locked()
            return self._is_loaded

    def _mark_unloaded_locked(self):
        self._is_loaded = False
        self._current_config = {}
        if self._command_queue is not None:
            try:
                self._command_queue.close()
            except Exception:
                pass
        if self._event_queue is not None:
            try:
                self._event_queue.close()
            except Exception:
                pass
        self._command_queue = None
        self._event_queue = None
        self._process = None

    def _ensure_worker(self):
        with self._state_lock:
            if self._process is not None and self._process.is_alive():
                return
            self._command_queue = self._mp_ctx.Queue()
            self._event_queue = self._mp_ctx.Queue()
            self._process = self._mp_ctx.Process(
                target=_generation_worker,
                args=(self._command_queue, self._event_queue),
            )
            self._process.daemon = True
            self._process.start()
            self._event_buffer = {}

    def _wait_for_event(self, request_id: str, timeout: float):
        if not self._event_queue:
            raise RuntimeError("Event queue not available")

        buffered = self._event_buffer.get(request_id)
        if buffered:
            return buffered.pop(0)

        while True:
            try:
                event_type, event_id, payload = self._event_queue.get(timeout=timeout)
            except queue.Empty as exc:
                raise exc

            if event_id == request_id:
                return event_type, payload

            self._event_buffer.setdefault(event_id, []).append((event_type, payload))

    def load_model(self, params: dict):
        """Load or reload the model. Skips if config is identical."""
        key = _config_key(params)
        with self._state_lock:
            if self._is_loaded and key == self._current_config:
                return
        self._cancel_event.clear()
        self._ensure_worker()
        if self._command_queue is None or self._event_queue is None:
            raise RuntimeError("Model worker not available")

        request_id = uuid.uuid4().hex
        self._command_queue.put({
            "type": "load",
            "params": params,
            "request_id": request_id,
        })
        deadline = time.monotonic() + 600
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("Model load timed out.")
            try:
                event_type, payload = self._wait_for_event(request_id, timeout=min(1.0, remaining))
            except queue.Empty:
                continue
            if event_type == "load_done":
                break
            if event_type == "load_error":
                raise RuntimeError(payload)

        with self._state_lock:
            self._current_config = key
            self._is_loaded = True

    def generate(
        self,
        params: dict,
        progress_callback: Optional[Callable] = None,
        preview_callback: Optional[Callable] = None,
    ) -> list[dict]:
        """Run image generation with the currently loaded model.

        Returns a list of dicts: {"image": data_uri, "width": int, "height": int}.
        """
        if not self.is_loaded:
            raise RuntimeError("Model not loaded. Please select a model.")

        self._cancel_event.clear()
        self._ensure_worker()
        if self._command_queue is None or self._event_queue is None:
            raise RuntimeError("Model worker not available")

        request_id = uuid.uuid4().hex
        self._command_queue.put({
            "type": "generate",
            "params": params,
            "request_id": request_id,
        })
        with self._generation_lock:
            while True:
                if self._cancel_event.is_set():
                    raise RuntimeError("Generation cancelled. Please reload the model before generating again.")

                with self._state_lock:
                    if self._process is None or not self._process.is_alive():
                        self._mark_unloaded_locked()
                        raise RuntimeError("Generation cancelled. Please reload the model before generating again.")

                try:
                    event_type, payload = self._wait_for_event(request_id, timeout=0.2)
                except queue.Empty:
                    continue

                if event_type == "progress" and progress_callback:
                    progress_callback(payload["step"], payload["steps"], payload["time"])
                    continue

                if event_type == "preview" and preview_callback:
                    preview_callback(payload["step"], payload["image"])
                    continue

                if event_type == "done":
                    return payload

                if event_type == "error":
                    raise RuntimeError(payload)

    def close(self):
        with self._state_lock:
            proc = self._process
            cmd_queue = self._command_queue
            event_queue = self._event_queue
            self._process = None
            self._command_queue = None
            self._event_queue = None
            self._is_loaded = False
            self._current_config = {}
            self._cancel_event.set()

        if cmd_queue is not None and proc is not None and proc.is_alive():
            try:
                cmd_queue.put({"type": "shutdown"})
            except Exception:
                pass
            proc.join(timeout=5)
            if proc.is_alive():
                proc.terminate()
                proc.join(timeout=2)
        if cmd_queue is not None:
            try:
                cmd_queue.close()
            except Exception:
                pass
        if event_queue is not None:
            try:
                event_queue.close()
            except Exception:
                pass

    def cancel_generation(self):
        self._cancel_event.set()
        with self._state_lock:
            proc = self._process
            cmd_queue = self._command_queue
            event_queue = self._event_queue
            self._process = None
            self._command_queue = None
            self._event_queue = None
            self._is_loaded = False
            self._current_config = {}

        if proc is not None and proc.is_alive():
            proc.terminate()
            proc.join(timeout=2)
        if cmd_queue is not None:
            try:
                cmd_queue.close()
            except Exception:
                pass
        if event_queue is not None:
            try:
                event_queue.close()
            except Exception:
                pass


def image_to_base64(img: Image.Image, fmt: str = "PNG") -> str:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def image_to_data_uri(img: Image.Image, fmt: str = "PNG") -> str:
    mime = f"image/{fmt.lower()}"
    return f"data:{mime};base64,{image_to_base64(img, fmt)}"
