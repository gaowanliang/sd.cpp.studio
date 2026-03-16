"""REST endpoints for the plugin system."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from plugin_base import PluginManager

# Set by app.py at startup
plugin_manager: PluginManager = None  # type: ignore[assignment]

router = APIRouter(prefix="/api/plugins", tags=["plugins"])


class PluginConfigUpdate(BaseModel):
    config: dict


class ActionRequest(BaseModel):
    action_id: str
    payload: dict = {}


@router.get("")
async def list_plugins():
    return {"plugins": plugin_manager.list_plugins_metadata()}


@router.get("/{name}/config")
async def get_plugin_config(name: str):
    if name not in plugin_manager.plugins:
        raise HTTPException(404, f"Plugin not found: {name}")
    return {"config": plugin_manager.get_config(name)}


@router.put("/{name}/config")
async def update_plugin_config(name: str, body: PluginConfigUpdate):
    if name not in plugin_manager.plugins:
        raise HTTPException(404, f"Plugin not found: {name}")
    try:
        updated = plugin_manager.set_config(name, body.config)
        return {"config": updated}
    except Exception as e:
        raise HTTPException(400, str(e))


@router.post("/{name}/action")
async def invoke_plugin_action(name: str, body: ActionRequest):
    plugin = plugin_manager.plugins.get(name)
    if not plugin:
        raise HTTPException(404, f"Plugin not found: {name}")
    cfg = plugin_manager.get_config(name)
    try:
        result = await plugin.handle_action(body.action_id, body.payload, cfg)
        return result
    except Exception as e:
        raise HTTPException(500, str(e))
