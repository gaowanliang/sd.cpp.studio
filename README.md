# sd.cpp.studio

A FastAPI + Vue 3 web UI for running `stable-diffusion.cpp` with model management, downloads, and a lightweight plugin system.

![Screenshot](screenshot.jpeg)

![Screenshot](screenshot2.jpeg)

**Features**

- Text-to-image generation with SSE progress and optional previews.
- Model selection for diffusion models, UNet, VAE, text encoders, and LoRA folders.
- Downloads page for Z-Image bundles, direct URL downloads, task monitoring, and local file management.
- Built-in support for Civitai and Hugging Face tokens, plus optional aria2 RPC downloads.
- Plugin framework with configurable settings and UI actions.
- Session-only generation history.

**Architecture**

- Backend: FastAPI (`backend/app.py`) + `stable_diffusion_cpp_python` worker process.
- Frontend: Vue 3 + Vite (`frontend/`).
- Plugins: Python modules in `backend/plugins/` using `BasePlugin`.
- Downloads: `backend/download_routes.py` (tasks are in-memory).

**Project Structure**

- `backend/` FastAPI server, plugins, and download endpoints.
- `frontend/` Vue 3 UI.
- `models/` Default model folders (stable-diffusion, unet, vae, text-encoder, lora).
- `outputs/` Generated images (if your workflow writes there).
- `download_settings.json` Download tokens and aria2 config.
- `backend/stable-diffusion.cpp/` Placeholder directory for upstream sources (not tracked).

**Quick Start (Development)**

1. Backend
   Run from the repo root:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r backend/requirements.txt
   python backend/app.py
   ```

   The API will be available at `http://localhost:8000`.

2. Frontend
   In a new terminal:

   ```bash
   cd frontend
   pnpm install
   pnpm dev
   ```

   Open `http://localhost:5173` (Vite dev server proxies `/api` to the backend).

**Production Build (Single Server)**
The backend serves static files from `<repo>/dist`. To host the UI from the backend:

```bash
cd frontend
pnpm build
```

Then copy `frontend/dist` to `<repo>/dist` before starting the backend.

**stable-diffusion.cpp Sources**
This repo does not vendor the upstream sources. Download them from
`https://github.com/leejet/stable-diffusion.cpp` and place the files into
`backend/stable-diffusion.cpp/`.

**Configuration**
The backend reads optional settings from `config.yaml` in the repo root. Useful keys include:

- `library.path` Path to the compiled `stable-diffusion.cpp` shared library.
- `server.host`, `server.port` Host and port for the backend server.
- `models.stable_diffusion_dir`, `models.unet_dir`, `models.vae_dir`, `models.text_encoder_dir`, `models.lora_dir`.
- `defaults` Default generation settings returned by `/api/config`.

If `config.yaml` is missing, the app uses built-in defaults.

**Downloads**

- Configure Civitai and Hugging Face tokens in the Downloads Settings panel.
- Configure aria2 RPC URL/secret to enable aria2 downloads.
- For aria2, Civitai API links are resolved to their final download URL before being passed to aria2.

**Plugins**

- Implement plugins in `backend/plugins/*.py` by subclassing `BasePlugin`.
- Plugin config is stored under `plugins` in `config.yaml`.
- Plugins can expose API routes and add actions in the UI.

**Notes**

- Model files are expected under `models/` by default. You can override paths in `config.yaml`.
- Download tasks are stored in memory and reset on server restart.
- Generation history is stored in the browser session.
