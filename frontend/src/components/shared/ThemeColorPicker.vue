<script setup lang="ts">
import { ref, onMounted, watch } from "vue";
import {
  Popover,
  PopoverContent,
  PopoverTrigger
} from "@/components/ui/popover";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";

const STORAGE_KEY = "sd.cpp.studio.themeColor";
const THEME_PROPERTIES = [
  "--primary",
  "--primary-foreground",
  "--sidebar-primary",
  "--sidebar-primary-foreground",
  "--ring",
];

const MATERIAL_COLORS = [
  { name: "Red", value: "#F44336" },
  { name: "Pink", value: "#E91E63" },
  { name: "Purple", value: "#9C27B0" },
  { name: "Deep Purple", value: "#673AB7" },
  { name: "Indigo", value: "#3F51B5" },
  { name: "Blue", value: "#2196F3" },
  { name: "Light Blue", value: "#03A9F4" },
  { name: "Cyan", value: "#00BCD4" },
  { name: "Teal", value: "#009688" },
  { name: "Green", value: "#4CAF50" },
  { name: "Light Green", value: "#8BC34A" },
  { name: "Lime", value: "#CDDC39" },
  { name: "Yellow", value: "#FFEB3B" },
  { name: "Amber", value: "#FFC107" },
  { name: "Orange", value: "#FF9800" },
  { name: "Deep Orange", value: "#FF5722" },
  { name: "Brown", value: "#795548" },
  { name: "Grey", value: "#9E9E9E" },
  { name: "Blue Grey", value: "#607D8B" },
];

const color = ref("#2196F3");
const ready = ref(false);
const useCustom = ref(false);

function isValidHex(value: string) {
  return /^#[0-9a-fA-F]{6}$/.test(value);
}

function hexToRgb(value: string) {
  const hex = value.replace("#", "");
  const r = parseInt(hex.slice(0, 2), 16);
  const g = parseInt(hex.slice(2, 4), 16);
  const b = parseInt(hex.slice(4, 6), 16);
  return { r, g, b };
}

function channelToLinear(channel: number) {
  const c = channel / 255;
  return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}

function getContrastColor(value: string) {
  const { r, g, b } = hexToRgb(value);
  const luminance =
    0.2126 * channelToLinear(r) +
    0.7152 * channelToLinear(g) +
    0.0722 * channelToLinear(b);
  return luminance > 0.6 ? "#0b0b0b" : "#f8fafc";
}

function applyThemeColor(value: string) {
  const root = document.documentElement;
  const foreground = getContrastColor(value);
  root.style.setProperty("--primary", value);
  root.style.setProperty("--primary-foreground", foreground);
  root.style.setProperty("--sidebar-primary", value);
  root.style.setProperty("--sidebar-primary-foreground", foreground);
  root.style.setProperty("--ring", value);
}

function clearThemeOverrides() {
  const root = document.documentElement;
  THEME_PROPERTIES.forEach((prop) => root.style.removeProperty(prop));
}

function getDefaultPrimary() {
  if (typeof window === "undefined") return color.value;
  const value = getComputedStyle(document.documentElement)
    .getPropertyValue("--primary")
    .trim();
  return value || color.value;
}

function saveThemeColor(value: string) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(STORAGE_KEY, value);
}

function setThemeColor(value: string) {
  if (!isValidHex(value)) return;
  useCustom.value = true;
  color.value = value;
}

function resetThemeColor() {
  if (typeof window === "undefined") return;
  clearThemeOverrides();
  window.localStorage.removeItem(STORAGE_KEY);
  useCustom.value = false;
  color.value = getDefaultPrimary();
}

onMounted(() => {
  if (typeof window === "undefined") {
    ready.value = true;
    return;
  }
  const saved = window.localStorage.getItem(STORAGE_KEY);
  if (saved && isValidHex(saved)) {
    useCustom.value = true;
    color.value = saved;
    applyThemeColor(saved);
  } else {
    useCustom.value = false;
    clearThemeOverrides();
    color.value = getDefaultPrimary();
  }
  ready.value = true;
});

watch(
  () => color.value,
  (value) => {
    if (!ready.value) return;
    if (!useCustom.value) return;
    if (!isValidHex(value)) return;
    applyThemeColor(value);
    saveThemeColor(value);
  }
);
</script>

<template>
  <Popover>
    <PopoverTrigger as-child>
      <button
        class="size-5 rounded-full border border-input shadow-xs transition-transform hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
        :style="{ backgroundColor: color }"
        aria-label="Theme color"
        title="Theme color"
      />
    </PopoverTrigger>
    <PopoverContent class="w-64 p-4">
      <div class="grid gap-3">
        <div class="text-sm font-medium">Theme Color</div>
        <div class="grid grid-cols-6 gap-2">
          <button
            v-for="preset in MATERIAL_COLORS"
            :key="preset.value"
            class="size-7 rounded-full border border-input transition-transform hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
            :style="{ backgroundColor: preset.value }"
            :title="preset.name"
            :aria-label="preset.name"
            @click="setThemeColor(preset.value)"
          />
        </div>
        <div class="flex items-center justify-between text-xs text-muted-foreground">
          <Label>Selected</Label>
          <span class="font-medium text-foreground">
            {{ useCustom ? color.toUpperCase() : "Default" }}
          </span>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          class="w-full"
          :disabled="!useCustom"
          @click="resetThemeColor"
        >
          Reset to Default
        </Button>
      </div>
    </PopoverContent>
  </Popover>
</template>
