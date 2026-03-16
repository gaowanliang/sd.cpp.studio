"""Plugin framework for sd.cpp.studio."""

import importlib.util
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

import yaml
from fastapi import APIRouter

logger = logging.getLogger(__name__)


class ConfigField:
    """Describes one config field for frontend rendering."""

    __slots__ = ("name", "label", "field_type", "default", "description")

    def __init__(
        self,
        name: str,
        label: str,
        field_type: str,  # "boolean" | "string" | "password" | "number"
        default: Any = None,
        description: str = "",
    ):
        self.name = name
        self.label = label
        self.field_type = field_type
        self.default = default
        self.description = description

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "label": self.label,
            "type": self.field_type,
            "default": self.default,
            "description": self.description,
        }


class PluginAction:
    """Describes a UI action button the plugin exposes on image cards."""

    __slots__ = ("action_id", "label", "icon")

    def __init__(self, action_id: str, label: str, icon: str = ""):
        self.action_id = action_id
        self.label = label
        self.icon = icon

    def to_dict(self) -> dict:
        return {"id": self.action_id, "label": self.label, "icon": self.icon}


class BasePlugin(ABC):
    """Abstract base class every plugin must inherit."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def display_name(self) -> str: ...

    @property
    def description(self) -> str:
        return ""

    @abstractmethod
    def config_schema(self) -> list[ConfigField]: ...

    def actions(self) -> list[PluginAction]:
        return []

    def get_router(self) -> Optional[APIRouter]:
        return None

    def on_config_loaded(self, config: dict) -> None:
        """Called when plugin config is loaded or updated."""
        pass

    def on_generation_complete(
        self, images: list[dict], params: dict, config: dict
    ) -> None:
        pass

    async def handle_action(
        self, action_id: str, payload: dict, config: dict
    ) -> dict:
        return {"ok": False, "error": f"Unknown action: {action_id}"}


class PluginManager:
    """Discovers, loads, and manages plugins."""

    def __init__(self, plugins_dir: Path, config_path: Path):
        self._plugins_dir = plugins_dir
        self._config_path = config_path
        self._plugins: dict[str, BasePlugin] = {}
        self._configs: dict[str, dict] = {}

    @property
    def plugins(self) -> dict[str, BasePlugin]:
        return self._plugins

    # -- Discovery --

    def discover(self) -> None:
        if not self._plugins_dir.is_dir():
            self._plugins_dir.mkdir(parents=True, exist_ok=True)
            return

        for py_file in sorted(self._plugins_dir.glob("*.py")):
            if py_file.name.startswith("_"):
                continue
            module_name = py_file.stem
            try:
                spec = importlib.util.spec_from_file_location(
                    f"plugins.{module_name}", py_file
                )
                if spec is None or spec.loader is None:
                    continue
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                for attr_name in dir(mod):
                    attr = getattr(mod, attr_name)
                    if (
                        isinstance(attr, type)
                        and issubclass(attr, BasePlugin)
                        and attr is not BasePlugin
                    ):
                        instance = attr()
                        self._plugins[instance.name] = instance
                        logger.info("Plugin loaded: %s", instance.name)
                        break
            except Exception:
                logger.exception("Failed to load plugin: %s", py_file.name)

    # -- Config persistence --

    def _read_yaml(self) -> dict:
        if not self._config_path.exists():
            return {}
        with open(self._config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def _write_yaml(self, data: dict) -> None:
        with open(self._config_path, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)

    def load_configs(self) -> None:
        saved = self._read_yaml().get("plugins", {})
        for name, plugin in self._plugins.items():
            defaults = {f.name: f.default for f in plugin.config_schema()}
            cfg = saved.get(name, {})
            merged = {**defaults, **{k: v for k, v in cfg.items() if k in defaults}}
            self._configs[name] = merged
        # Notify plugins of their loaded config
        for name, plugin in self._plugins.items():
            try:
                plugin.on_config_loaded(self._configs[name])
            except Exception:
                logger.exception("Plugin %s.on_config_loaded failed", name)

    def get_config(self, plugin_name: str) -> dict:
        return dict(self._configs.get(plugin_name, {}))

    def set_config(self, plugin_name: str, new_config: dict) -> dict:
        plugin = self._plugins.get(plugin_name)
        if not plugin:
            raise KeyError(f"Unknown plugin: {plugin_name}")
        schema_keys = {f.name for f in plugin.config_schema()}
        filtered = {k: v for k, v in new_config.items() if k in schema_keys}
        self._configs[plugin_name] = filtered
        # Persist to config.yaml
        data = self._read_yaml()
        data.setdefault("plugins", {})[plugin_name] = filtered
        self._write_yaml(data)
        # Notify plugin of config change
        try:
            plugin.on_config_loaded(filtered)
        except Exception:
            logger.exception("Plugin %s.on_config_loaded failed", plugin_name)
        return filtered

    # -- Hook dispatch --

    def fire_on_generation_complete(
        self, images: list[dict], params: dict
    ) -> None:
        for name, plugin in self._plugins.items():
            cfg = self.get_config(name)
            if not cfg.get("enabled", False):
                continue
            try:
                plugin.on_generation_complete(images, params, cfg)
            except Exception:
                logger.exception("Plugin %s.on_generation_complete failed", name)

    # -- Metadata for frontend --

    def list_plugins_metadata(self) -> list[dict]:
        result = []
        for name, plugin in self._plugins.items():
            result.append(
                {
                    "name": plugin.name,
                    "display_name": plugin.display_name,
                    "description": plugin.description,
                    "config_schema": [f.to_dict() for f in plugin.config_schema()],
                    "actions": [a.to_dict() for a in plugin.actions()],
                    "config": self.get_config(name),
                }
            )
        return result
