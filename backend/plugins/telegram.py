"""Telegram Sender plugin for sd.cpp.studio.

Full-featured plugin ported from EasyDiffusion telegram_plugin:
- WebP preview photo with caption
- JXL lossless + AVIF lossy document uploads via sendMediaGroup
- XMP / EXIF metadata embedding in all image formats
- Structured metadata messages with item packing / splitting
- MongoDB gallery storage (optional)
- Proxy fallback (official API → user-configured proxy)
"""

import base64
import io
import json
import logging
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta

import requests
from PIL import Image

from plugin_base import BasePlugin, ConfigField, PluginAction

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional dependencies – auto-install on first load
# ---------------------------------------------------------------------------

_HAS_PILLOW_JXL = False
_HAS_PILLOW_AVIF = False

try:
    import pymongo
except Exception:
    pymongo = None


def _ensure_optional_module(module_name: str, pip_packages: list[str]) -> bool:
    try:
        __import__(module_name)
        logger.info("Telegram plugin: optional module ready: %s", module_name)
        return True
    except Exception:
        pass

    for pkg in pip_packages:
        try:
            logger.info("Telegram plugin: installing %s for %s", pkg, module_name)
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", pkg],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            __import__(module_name)
            logger.info("Telegram plugin: installed %s via %s", module_name, pkg)
            return True
        except Exception:
            pass

    logger.warning("Telegram plugin: %s unavailable, related formats disabled", module_name)
    return False


_HAS_PILLOW_JXL = _ensure_optional_module("pillow_jxl", ["pillow-jxl-plugin", "pillow_jxl", "pillow-jxl"])
_HAS_PILLOW_AVIF = _ensure_optional_module("pillow_avif", ["pillow-avif-plugin", "pillow_avif_plugin"])

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TELEGRAM_OFFICIAL_BASE = "https://api.telegram.org"
TELEGRAM_MESSAGE_MAX_LEN = 4096
TELEGRAM_SAFE_MSG_LEN = 3800
TIMESTAMP_RETRY_MAX = 50

_base_url_cache: dict[str, dict] = {}
_BASE_URL_TTL = 300  # seconds


# ---------------------------------------------------------------------------
# Telegram API base URL resolution with caching + fallback
# ---------------------------------------------------------------------------

def _get_telegram_base(bot_token: str, proxy_url: str = "") -> str:
    cached = _base_url_cache.get(bot_token)
    now = time.time()
    if cached and (now - cached["ts"]) < _BASE_URL_TTL:
        return cached["base"]

    # Try official API
    try:
        resp = requests.get(f"{TELEGRAM_OFFICIAL_BASE}/bot{bot_token}/getMe", timeout=5)
        if resp.ok:
            _base_url_cache[bot_token] = {"base": TELEGRAM_OFFICIAL_BASE, "ts": now}
            return TELEGRAM_OFFICIAL_BASE
    except Exception:
        pass

    # Fallback to user-configured proxy
    fallback = proxy_url.rstrip("/") if proxy_url else ""
    if fallback:
        _base_url_cache[bot_token] = {"base": fallback, "ts": now}
        return fallback

    # No proxy configured – still use official (may fail on send)
    _base_url_cache[bot_token] = {"base": TELEGRAM_OFFICIAL_BASE, "ts": now}
    return TELEGRAM_OFFICIAL_BASE


def _mark_base_unhealthy(bot_token: str, failed_base: str, proxy_url: str = ""):
    alt = proxy_url.rstrip("/") if proxy_url else ""
    if failed_base == TELEGRAM_OFFICIAL_BASE and alt:
        _base_url_cache[bot_token] = {"base": alt, "ts": time.time()}
    elif alt and failed_base == alt:
        _base_url_cache[bot_token] = {"base": TELEGRAM_OFFICIAL_BASE, "ts": time.time()}


# ---------------------------------------------------------------------------
# Markdown / message formatting
# ---------------------------------------------------------------------------

def _sanitize_code_text(text) -> str:
    if text is None:
        return ""
    return str(text).replace("`", "'")


def _split_long_text_for_code(text: str, max_len: int) -> list[str]:
    if not text:
        return [""]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_len:
        split_at = max(
            remaining.rfind("\n", 0, max_len),
            remaining.rfind(";", 0, max_len),
            remaining.rfind(",", 0, max_len),
            remaining.rfind(" ", 0, max_len),
        )
        if split_at <= 0:
            split_at = max_len
        chunks.append(remaining[:split_at])
        remaining = remaining[split_at:]
    if remaining:
        chunks.append(remaining)
    return chunks


def _build_message_items(prompt: str, metadata: dict, image_id: str | None = None) -> list[dict]:
    items: list[dict] = []

    if image_id:
        items.append({"title": "🆔 Image ID", "value": _sanitize_code_text(image_id)})

    items.append({"title": "💡 Prompt", "value": _sanitize_code_text(prompt or "Image")})

    if not metadata:
        return items

    neg = metadata.get("negative_prompt")
    if neg:
        items.append({"title": "⚠️ Negative", "value": _sanitize_code_text(neg)})

    model = metadata.get("model")
    if model:
        items.append({"title": "🧩 Model", "value": _sanitize_code_text(model)})

    seed = metadata.get("seed")
    if seed is not None:
        items.append({"title": "🎲 Seed", "value": _sanitize_code_text(seed)})

    lora = metadata.get("lora")
    if lora:
        items.append({"title": "🎨 LoRA", "value": _sanitize_code_text(lora)})

    vae = metadata.get("vae")
    if vae:
        items.append({"title": "🔧 VAE", "value": _sanitize_code_text(vae)})

    # Core generation params
    param_lines: list[str] = []
    steps = metadata.get("steps")
    if steps is not None:
        param_lines.append(f"Steps: {steps}")
    cfg = metadata.get("cfg_scale")
    if cfg is not None:
        param_lines.append(f"CFG: {cfg}")
    sampler = metadata.get("sampler")
    if sampler:
        param_lines.append(f"Sampler: {sampler}")
    width = metadata.get("width")
    height = metadata.get("height")
    if width and height:
        param_lines.append(f"Size: {width}x{height}")
    clip_skip = metadata.get("clip_skip")
    if clip_skip:
        param_lines.append(f"Clip Skip: {clip_skip}")
    strength = metadata.get("strength")
    if strength is not None:
        param_lines.append(f"Img2Img Strength: {strength}")

    if param_lines:
        items.append({"title": "⚙️ Params", "value": _sanitize_code_text("\n".join(param_lines))})

    return items


def _render_item_block(title: str, value: str) -> str:
    return f"{title}\n`{value}`"


def _pack_items_to_messages(items: list[dict], max_len: int = TELEGRAM_SAFE_MSG_LEN) -> list[str]:
    messages: list[str] = []
    current = ""

    for item in items:
        title = item["title"]
        value = item["value"]
        full_block = _render_item_block(title, value)

        if len(full_block) <= max_len:
            if not current:
                current = full_block
            elif len(current) + 2 + len(full_block) <= max_len:
                current = current + "\n\n" + full_block
            else:
                messages.append(current)
                current = full_block
            continue

        if current:
            messages.append(current)
            current = ""

        block_overhead = len(title) + 4
        max_value_len = max(1, max_len - block_overhead)
        value_chunks = _split_long_text_for_code(value, max_value_len)

        for idx, chunk in enumerate(value_chunks, start=1):
            part_title = title if len(value_chunks) == 1 else f"{title} ({idx}/{len(value_chunks)})"
            part_block = _render_item_block(part_title, chunk)
            if len(part_block) > max_len:
                hard_max = max(1, max_len - len(part_title) - 4)
                for h_idx, hard_chunk in enumerate(_split_long_text_for_code(chunk, hard_max), 1):
                    messages.append(_render_item_block(f"{part_title}.{h_idx}", hard_chunk))
            else:
                messages.append(part_block)

    if current:
        messages.append(current)
    return messages


def _send_split_markdown_messages(
    bot_token: str,
    chat_id: str,
    base: str,
    items: list[dict],
    proxy_url: str = "",
    reply_to_message_id: int | None = None,
):
    messages = _pack_items_to_messages(items)
    if not messages:
        return

    previous_message_id = None
    for idx, text in enumerate(messages):
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "Markdown",
            "disable_web_page_preview": True,
        }
        if idx == 0 and reply_to_message_id:
            payload["reply_to_message_id"] = reply_to_message_id
        elif idx > 0 and previous_message_id:
            payload["reply_to_message_id"] = previous_message_id

        url = f"{base}/bot{bot_token}/sendMessage"
        resp = requests.post(url, data=payload, timeout=30)

        if not resp.ok:
            alt_base = proxy_url.rstrip("/") if proxy_url and base == TELEGRAM_OFFICIAL_BASE else TELEGRAM_OFFICIAL_BASE
            if alt_base and alt_base != base:
                resp = requests.post(f"{alt_base}/bot{bot_token}/sendMessage", data=payload, timeout=30)

        if resp.ok:
            try:
                result = resp.json()
                if result.get("ok"):
                    previous_message_id = result["result"].get("message_id")
            except Exception:
                pass
        else:
            logger.warning("Telegram plugin: sendMessage failed: %s %s", resp.status_code, resp.text[:200])


# ---------------------------------------------------------------------------
# XMP / EXIF metadata embedding
# ---------------------------------------------------------------------------

def _build_xmp_from_metadata(prompt: str, metadata: dict) -> bytes:
    import html as _html

    all_meta = {"prompt": prompt or ""}
    if metadata:
        all_meta.update({k: v for k, v in metadata.items() if v is not None})

    meta_json = json.dumps(all_meta, ensure_ascii=False, default=str)
    escaped = _html.escape(meta_json)

    xmp = (
        "<?xpacket begin='\ufeff' id='W5M0MpCehiHzreSzNTczkc9d'?>"
        "<x:xmpmeta xmlns:x='adobe:ns:meta/'>"
        "<rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>"
        "<rdf:Description rdf:about=''"
        " xmlns:dc='http://purl.org/dc/elements/1.1/'"
        " xmlns:sd='http://stable-diffusion.org/ns/1.0/'>"
        f"<dc:description>{escaped}</dc:description>"
        f"<sd:prompt>{_html.escape(str(all_meta.get('prompt', '')))}</sd:prompt>"
        f"<sd:seed>{_html.escape(str(all_meta.get('seed', '')))}</sd:seed>"
        f"<sd:model>{_html.escape(str(all_meta.get('model', '')))}</sd:model>"
        f"<sd:steps>{_html.escape(str(all_meta.get('steps', '')))}</sd:steps>"
        f"<sd:cfg_scale>{_html.escape(str(all_meta.get('cfg_scale', '')))}</sd:cfg_scale>"
        f"<sd:sampler>{_html.escape(str(all_meta.get('sampler', '')))}</sd:sampler>"
        f"<sd:negative_prompt>{_html.escape(str(all_meta.get('negative_prompt', '')))}</sd:negative_prompt>"
        f"<sd:width>{_html.escape(str(all_meta.get('width', '')))}</sd:width>"
        f"<sd:height>{_html.escape(str(all_meta.get('height', '')))}</sd:height>"
        f"<sd:lora>{_html.escape(str(all_meta.get('lora', '')))}</sd:lora>"
        f"<sd:vae>{_html.escape(str(all_meta.get('vae', '')))}</sd:vae>"
        "</rdf:Description>"
        "</rdf:RDF>"
        "</x:xmpmeta>"
        "<?xpacket end='w'?>"
    )
    return xmp.encode("utf-8")


def _build_a1111_exif_bytes(prompt: str, metadata: dict) -> bytes | None:
    if not metadata:
        metadata = {}

    parts: list[str] = []
    if prompt:
        parts.append(str(prompt).strip())

    neg = metadata.get("negative_prompt")
    if neg:
        parts.append(f"Negative prompt: {str(neg).strip()}")

    params: list[str] = []

    def _add(key: str, name: str):
        val = metadata.get(key)
        if val is not None:
            params.append(f"{name}: {val}")

    _add("steps", "Steps")
    _add("sampler", "Sampler")
    _add("cfg_scale", "CFG scale")
    _add("seed", "Seed")

    width = metadata.get("width")
    height = metadata.get("height")
    if width and height:
        params.append(f"Size: {width}x{height}")

    _add("model", "Model")
    _add("vae", "VAE")
    _add("clip_skip", "Clip skip")
    _add("lora", "LoRA")
    _add("strength", "Denoising strength")

    if params:
        parts.append(", ".join(params))

    geninfo = "\n".join(parts)

    try:
        exif = Image.Exif()
        exif[37510] = b"UNICODE\x00" + geninfo.encode("utf-8")
        return exif.tobytes()
    except Exception as e:
        logger.warning("Telegram plugin: Failed to build EXIF: %s", e)
        return None


# ---------------------------------------------------------------------------
# Image format encoders (JXL, AVIF) with metadata
# ---------------------------------------------------------------------------

def _image_to_jxl_bytes(img_bytes: bytes, prompt: str = "", metadata: dict | None = None):
    """Encode to lossless JXL. Returns (bytes, mime, filename) or (None, None, None)."""
    if not _HAS_PILLOW_JXL:
        return None, None, None

    xmp_data = None
    exif_data = None
    if prompt or metadata:
        try:
            xmp_data = _build_xmp_from_metadata(prompt, metadata or {})
        except Exception:
            pass
        try:
            exif_data = _build_a1111_exif_bytes(prompt, metadata or {})
        except Exception:
            pass

    try:
        with Image.open(io.BytesIO(img_bytes)) as img:
            for fmt in ("JPEGXL", "JXL"):
                for include_meta in (True, False):
                    try:
                        buf = io.BytesIO()
                        kwargs: dict = {"format": fmt, "lossless": True}
                        if include_meta:
                            if xmp_data:
                                kwargs["xmp"] = xmp_data
                            if exif_data:
                                kwargs["exif"] = exif_data
                        img.save(buf, **kwargs)
                        return buf.getvalue(), "image/jxl", "image.jxl"
                    except Exception:
                        continue
    except Exception as e:
        logger.warning("Telegram plugin: JXL encode failed: %s", e)
    return None, None, None


def _image_to_avif_bytes(img_bytes: bytes, prompt: str = "", metadata: dict | None = None):
    """Encode to AVIF. Returns (bytes, mime, filename) or (None, None, None)."""
    if not _HAS_PILLOW_AVIF:
        return None, None, None

    xmp_data = None
    exif_data = None
    if prompt or metadata:
        try:
            xmp_data = _build_xmp_from_metadata(prompt, metadata or {})
        except Exception:
            pass
        try:
            exif_data = _build_a1111_exif_bytes(prompt, metadata or {})
        except Exception:
            pass

    try:
        with Image.open(io.BytesIO(img_bytes)) as img:
            for include_meta in (True, False):
                try:
                    buf = io.BytesIO()
                    kwargs: dict = {"format": "AVIF", "quality": 85}
                    if include_meta:
                        if xmp_data:
                            kwargs["xmp"] = xmp_data
                        if exif_data:
                            kwargs["exif"] = exif_data
                    img.save(buf, **kwargs)
                    return buf.getvalue(), "image/avif", "image.avif"
                except Exception:
                    continue
    except Exception as e:
        logger.warning("Telegram plugin: AVIF encode failed: %s", e)
    return None, None, None


# ---------------------------------------------------------------------------
# MongoDB gallery storage
# ---------------------------------------------------------------------------

def _utcnow_ms():
    now = datetime.utcnow()
    return now.replace(microsecond=(now.microsecond // 1000) * 1000)


def _is_duplicate_key_error(exc) -> bool:
    try:
        if pymongo is not None and hasattr(pymongo, "errors") and isinstance(exc, pymongo.errors.DuplicateKeyError):
            return True
    except Exception:
        pass
    if getattr(exc, "code", None) == 11000:
        return True
    return "E11000 duplicate key" in str(exc)


def _save_gallery_entry(
    mongo_uri: str,
    bot_token: str,
    chat_id: str,
    file_id_jxl: str,
    file_id_avif: str,
    prompt: str,
    metadata: dict,
    image_uuid: str | None = None,
) -> bool:
    if not file_id_jxl and not file_id_avif:
        return False

    global pymongo
    if pymongo is None:
        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "pymongo", "dnspython"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            import pymongo as _p
            pymongo = _p
        except Exception as e:
            logger.error("Telegram plugin: cannot install pymongo: %s", e)
            return False

    try:
        with pymongo.MongoClient(mongo_uri) as client:
            db = client["magic_plugin_db"]
            collection = db["gallery"]
            base_doc: dict = {"prompt": prompt, "metadata": metadata or {}}
            telegram_doc: dict = {}
            if bot_token:
                telegram_doc["bot_token"] = bot_token
            if chat_id:
                telegram_doc["chat_id"] = chat_id
            if file_id_jxl:
                telegram_doc["file_id"] = file_id_jxl
                telegram_doc["file_id_format"] = "jxl"
            if file_id_avif:
                telegram_doc["file_id_lossy"] = file_id_avif
                telegram_doc["file_id_lossy_format"] = "avif"
            if image_uuid:
                telegram_doc["uuid"] = image_uuid
            if telegram_doc:
                base_doc["telegram"] = telegram_doc

            base_ts = _utcnow_ms()
            for attempt in range(TIMESTAMP_RETRY_MAX):
                doc = dict(base_doc)
                doc["timestamp"] = base_ts + timedelta(milliseconds=attempt)
                try:
                    collection.insert_one(doc)
                    logger.info("Telegram plugin: gallery entry saved.")
                    return True
                except Exception as insert_e:
                    if _is_duplicate_key_error(insert_e) and attempt < TIMESTAMP_RETRY_MAX - 1:
                        continue
                    logger.error("Telegram plugin: gallery insert failed: %s", insert_e)
                    return False
    except Exception as e:
        logger.error("Telegram plugin: gallery save error: %s", e)
        return False


# ---------------------------------------------------------------------------
# Core send pipeline
# ---------------------------------------------------------------------------

def _extract_metadata(params: dict) -> dict:
    """Extract metadata dict from sd.cpp.studio generation params."""
    import os

    def _basename(path):
        if not path:
            return None
        return os.path.splitext(os.path.basename(str(path)))[0]

    meta: dict = {}

    model_path = params.get("model_path")
    if model_path:
        meta["model"] = _basename(model_path)

    meta["seed"] = params.get("seed")
    meta["steps"] = params.get("sample_steps")
    meta["cfg_scale"] = params.get("cfg_scale")
    meta["sampler"] = params.get("sample_method")
    meta["negative_prompt"] = params.get("negative_prompt")
    meta["width"] = params.get("width")
    meta["height"] = params.get("height")

    lora = params.get("lora_model_dir")
    if lora:
        meta["lora"] = _basename(lora)

    vae_path = params.get("vae_path")
    if vae_path:
        meta["vae"] = _basename(vae_path)

    clip_skip = params.get("clip_skip")
    if clip_skip:
        meta["clip_skip"] = clip_skip

    strength = params.get("strength")
    if strength is not None and params.get("init_image") is not None:
        meta["strength"] = strength

    return {k: v for k, v in meta.items() if v is not None}


def _send_photo(
    bot_token: str,
    chat_id: str,
    img_bytes: bytes,
    media_uuid: str,
    caption: str,
    base: str,
    proxy_url: str = "",
) -> tuple[bool, int | None]:
    """Send WebP preview photo. Returns (success, photo_message_id)."""
    url = f"{base}/bot{bot_token}/sendPhoto"

    # Convert to WebP for smaller upload
    try:
        pil_img = Image.open(io.BytesIO(img_bytes))
        webp_buf = io.BytesIO()
        pil_img.save(webp_buf, format="WEBP", quality=90)
        webp_bytes = webp_buf.getvalue()
    except Exception:
        webp_bytes = img_bytes

    files = {"photo": (f"{media_uuid}.webp", webp_bytes, "image/webp")}
    data = {"chat_id": chat_id, "caption": caption[:1024], "parse_mode": "Markdown"}

    response = None
    try:
        response = requests.post(url, data=data, files=files, timeout=30)
        if not response.ok:
            # Retry without parse_mode
            data_retry = dict(data)
            data_retry.pop("parse_mode", None)
            files2 = {"photo": (f"{media_uuid}.webp", webp_bytes, "image/webp")}
            response = requests.post(url, data=data_retry, files=files2, timeout=30)

        # Fallback to alternate endpoint
        if not response.ok:
            alt = proxy_url.rstrip("/") if proxy_url and base == TELEGRAM_OFFICIAL_BASE else TELEGRAM_OFFICIAL_BASE
            if alt and alt != base:
                files3 = {"photo": (f"{media_uuid}.webp", webp_bytes, "image/webp")}
                response = requests.post(f"{alt}/bot{bot_token}/sendPhoto", data=data, files=files3, timeout=30)

        if response and response.ok:
            result = response.json()
            if result.get("ok"):
                msg_id = result["result"].get("message_id")
                return True, msg_id
        if response and response.status_code >= 500:
            _mark_base_unhealthy(bot_token, base, proxy_url)
        return False, None
    except Exception as e:
        logger.error("Telegram plugin: sendPhoto exception: %s", e)
        _mark_base_unhealthy(bot_token, base, proxy_url)
        return False, None


def _send_documents(
    bot_token: str,
    chat_id: str,
    img_bytes: bytes,
    media_uuid: str,
    prompt: str,
    metadata: dict,
    base: str,
    proxy_url: str = "",
) -> dict:
    """Send JXL + AVIF documents. Returns {"uuid", "jxl"?, "avif"?}."""
    file_ids: dict = {"uuid": media_uuid}

    jxl_bytes, jxl_mime, _ = _image_to_jxl_bytes(img_bytes, prompt, metadata)
    avif_bytes, avif_mime, _ = _image_to_avif_bytes(img_bytes, prompt, metadata)

    if jxl_bytes is None and avif_bytes is None:
        logger.warning("Telegram plugin: both JXL and AVIF unavailable, skipping documents.")
        return file_ids

    # Build documents list for sendMediaGroup
    media_list = []
    files_group: dict = {}
    if jxl_bytes is not None:
        media_list.append({"type": "document", "media": "attach://file_jxl"})
        files_group["file_jxl"] = (f"{media_uuid}.jxl", jxl_bytes, jxl_mime or "image/jxl")
    if avif_bytes is not None:
        media_list.append({"type": "document", "media": "attach://file_avif"})
        files_group["file_avif"] = (f"{media_uuid}.avif", avif_bytes, avif_mime or "image/avif")

    if not media_list:
        return file_ids

    data_group = {"chat_id": chat_id, "media": json.dumps(media_list)}

    # Try sendMediaGroup first, then fallback to individual sendDocument
    attempt_bases = [base]
    alt = proxy_url.rstrip("/") if proxy_url and base == TELEGRAM_OFFICIAL_BASE else TELEGRAM_OFFICIAL_BASE
    if alt and alt != base:
        attempt_bases.append(alt)

    def _send_document_single(attempt_base: str, file_bytes: bytes, filename: str, mime_type: str) -> str | None:
        try:
            url = f"{attempt_base}/bot{bot_token}/sendDocument"
            r = requests.post(url, data={"chat_id": chat_id}, files={"document": (filename, file_bytes, mime_type)}, timeout=60)
            if r.ok:
                return ((r.json() or {}).get("result") or {}).get("document", {}).get("file_id")
        except Exception:
            pass
        return None

    for attempt_base in attempt_bases:
        try:
            if len(media_list) >= 2:
                url_group = f"{attempt_base}/bot{bot_token}/sendMediaGroup"
                resp = requests.post(url_group, data=data_group, files=files_group, timeout=60)
                if resp.ok:
                    msgs = (resp.json() or {}).get("result") or []
                    if len(msgs) >= 1:
                        fid = (msgs[0].get("document") or {}).get("file_id")
                        if fid:
                            key = "jxl" if jxl_bytes is not None else "avif"
                            file_ids[key] = fid
                    if len(msgs) >= 2:
                        fid = (msgs[1].get("document") or {}).get("file_id")
                        if fid:
                            file_ids["avif"] = fid
                    if "jxl" in file_ids or "avif" in file_ids:
                        return file_ids
                elif resp.status_code >= 500:
                    _mark_base_unhealthy(bot_token, attempt_base, proxy_url)

            # Fallback: individual sendDocument
            if jxl_bytes is not None:
                fid = _send_document_single(attempt_base, jxl_bytes, f"{media_uuid}.jxl", jxl_mime or "image/jxl")
                if fid:
                    file_ids["jxl"] = fid
            if avif_bytes is not None:
                fid = _send_document_single(attempt_base, avif_bytes, f"{media_uuid}.avif", avif_mime or "image/avif")
                if fid:
                    file_ids["avif"] = fid
            if "jxl" in file_ids or "avif" in file_ids:
                return file_ids
        except Exception as e:
            logger.warning("Telegram plugin: document send via %s failed: %s", attempt_base, e)
            _mark_base_unhealthy(bot_token, attempt_base, proxy_url)

    return file_ids


def _full_send_pipeline(
    img_bytes: bytes,
    prompt: str,
    metadata: dict,
    bot_token: str,
    chat_id: str,
    proxy_url: str = "",
    send_to_database: bool = False,
    mongo_uri: str = "",
) -> dict:
    """Full pipeline: photo → metadata messages → documents → gallery save."""
    media_uuid = uuid.uuid4().hex
    base = _get_telegram_base(bot_token, proxy_url)

    # 1. Send preview photo
    short_caption = "✅ *Generation Complete*"
    photo_ok, photo_msg_id = _send_photo(bot_token, chat_id, img_bytes, media_uuid, short_caption, base, proxy_url)

    if not photo_ok:
        logger.warning("Telegram plugin: photo send failed.")

    # 2. Send metadata messages
    detail_items = _build_message_items(prompt, metadata, image_id=media_uuid)
    try:
        _send_split_markdown_messages(bot_token, chat_id, base, detail_items, proxy_url, reply_to_message_id=photo_msg_id)
    except Exception as e:
        logger.warning("Telegram plugin: metadata messages failed: %s", e)

    # 3. Send JXL + AVIF documents
    file_ids = _send_documents(bot_token, chat_id, img_bytes, media_uuid, prompt, metadata, base, proxy_url)

    # 4. Save to MongoDB gallery (optional)
    saved_to_db = False
    if send_to_database and mongo_uri:
        fid_jxl = file_ids.get("jxl", "")
        fid_avif = file_ids.get("avif", "")
        if fid_jxl or fid_avif:
            try:
                saved_to_db = _save_gallery_entry(
                    mongo_uri, bot_token, chat_id, fid_jxl, fid_avif,
                    prompt, metadata, image_uuid=media_uuid,
                )
            except Exception as e:
                logger.error("Telegram plugin: gallery save failed: %s", e)

    return {
        "ok": photo_ok,
        "uuid": media_uuid,
        "file_ids": file_ids,
        "saved_to_db": saved_to_db,
    }


# ---------------------------------------------------------------------------
# Plugin class
# ---------------------------------------------------------------------------

class TelegramPlugin(BasePlugin):
    @property
    def name(self) -> str:
        return "telegram"

    @property
    def display_name(self) -> str:
        return "Telegram Sender"

    @property
    def description(self) -> str:
        return "Send generated images to a Telegram chat (photo + JXL/AVIF documents + metadata)"

    def config_schema(self) -> list[ConfigField]:
        return [
            ConfigField("enabled", "Enabled", "boolean", default=False, description="Auto-send images after generation"),
            ConfigField("bot_token", "Bot Token", "password", default="", description="Telegram Bot API token from @BotFather"),
            ConfigField("chat_id", "Chat ID", "string", default="", description="Telegram chat/channel ID to send to"),
            ConfigField("proxy_url", "Proxy URL", "string", default="", description="Optional proxy for Telegram API (leave empty for direct)"),
            ConfigField("send_to_database", "Save to Database", "boolean", default=False, description="Save image file IDs to MongoDB gallery"),
            ConfigField("mongo_uri", "MongoDB URI", "password", default="", description="MongoDB connection string (required if database enabled)"),
        ]

    def actions(self) -> list[PluginAction]:
        return [
            PluginAction("send", "Send to Telegram", icon="IconBrandTelegram"),
        ]

    def on_generation_complete(self, images: list[dict], params: dict, config: dict) -> None:
        bot_token = config.get("bot_token", "")
        chat_id = config.get("chat_id", "")
        proxy_url = config.get("proxy_url", "")
        send_to_db = config.get("send_to_database", False)
        mongo_uri = config.get("mongo_uri", "")

        if not bot_token or not chat_id:
            return

        metadata = _extract_metadata(params)
        prompt = params.get("prompt", "")

        for img in images:
            try:
                image_data_uri = img.get("image", "")
                if not image_data_uri:
                    continue
                # Decode data URI → raw bytes
                if "," in image_data_uri:
                    _, b64data = image_data_uri.split(",", 1)
                else:
                    b64data = image_data_uri
                img_bytes = base64.b64decode(b64data)

                result = _full_send_pipeline(
                    img_bytes, prompt, metadata,
                    bot_token, chat_id, proxy_url,
                    send_to_db, mongo_uri,
                )
                if result.get("ok"):
                    logger.info("Telegram plugin: image sent (uuid=%s)", result.get("uuid"))
                else:
                    logger.warning("Telegram plugin: send failed for image")
            except Exception:
                logger.exception("Telegram plugin: failed to process image")

    async def handle_action(self, action_id: str, payload: dict, config: dict) -> dict:
        if action_id != "send":
            return {"ok": False, "error": f"Unknown action: {action_id}"}

        bot_token = config.get("bot_token", "")
        chat_id = config.get("chat_id", "")
        proxy_url = config.get("proxy_url", "")
        send_to_db = config.get("send_to_database", False)
        mongo_uri = config.get("mongo_uri", "")
        image_data_uri = payload.get("image", "")
        caption = payload.get("prompt", "")

        if not bot_token or not chat_id:
            return {"ok": False, "error": "Bot token and Chat ID are required. Configure in Settings → Plugins."}
        if not image_data_uri:
            return {"ok": False, "error": "No image data provided"}

        # Decode data URI
        if "," in image_data_uri:
            _, b64data = image_data_uri.split(",", 1)
        else:
            b64data = image_data_uri
        img_bytes = base64.b64decode(b64data)

        metadata = {}
        for key in ("seed", "steps", "sampler", "width", "height"):
            val = payload.get(key)
            if val is not None:
                metadata[key] = val

        return _full_send_pipeline(
            img_bytes, caption, metadata,
            bot_token, chat_id, proxy_url,
            send_to_db, mongo_uri,
        )
