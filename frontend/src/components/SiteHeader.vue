<script setup lang="ts">
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { SidebarTrigger } from "@/components/ui/sidebar";
import { Badge } from "@/components/ui/badge";
import { IconBrush, IconDownload, IconHistory, IconSettings } from "@tabler/icons-vue";
import { useGenerationStore } from "@/stores/generation";
import { computed } from "vue";

const props = defineProps<{
  modelValue: "generate" | "history" | "settings" | "downloads";
}>();

const emit = defineEmits<{
  "update:modelValue": [value: "generate" | "history" | "settings" | "downloads"];
}>();

const gen = useGenerationStore();

const MODEL_EXT_RE = /\.(safetensors|ckpt|gguf|bin|pt|pth)$/i;

function fileStemFromPath(value: string) {
  if (!value) return "";
  const normalized = value.replace(/\\/g, "/");
  const baseName = normalized.split("/").pop() || normalized;
  return baseName.replace(MODEL_EXT_RE, "");
}

const modelLabel = computed(() => {
  if (gen.modelPath) {
    return fileStemFromPath(gen.modelPath);
  }
  if (gen.diffusionModelPath && gen.diffusionModelPath !== "none") {
    return fileStemFromPath(gen.diffusionModelPath);
  }
  return "";
});
</script>

<template>
  <header
    class="flex h-(--header-height) shrink-0 items-center gap-2 border-b transition-[width,height] ease-linear group-has-data-[collapsible=icon]/sidebar-wrapper:h-(--header-height)"
  >
    <div class="flex w-full items-center gap-1 px-4 lg:gap-2 lg:px-6">
      <div class="flex items-center gap-1">
        <Button
          :variant="modelValue === 'generate' ? 'default' : 'ghost'"
          size="sm"
          class="h-7 text-xs"
          @click="emit('update:modelValue', 'generate')"
        >
          <IconBrush class="size-3.5 mr-1" />
          Generate
        </Button>
        <Button
          :variant="modelValue === 'history' ? 'default' : 'ghost'"
          size="sm"
          class="h-7 text-xs"
          @click="emit('update:modelValue', 'history')"
        >
          <IconHistory class="size-3.5 mr-1" />
          History
        </Button>
        <Button
          :variant="modelValue === 'downloads' ? 'default' : 'ghost'"
          size="sm"
          class="h-7 text-xs"
          @click="emit('update:modelValue', 'downloads')"
        >
          <IconDownload class="size-3.5 mr-1" />
          Downloads
        </Button>
        <Button
          :variant="modelValue === 'settings' ? 'default' : 'ghost'"
          size="sm"
          class="h-7 text-xs"
          @click="emit('update:modelValue', 'settings')"
        >
          <IconSettings class="size-3.5 mr-1" />
          Settings
        </Button>
      </div>
      <Badge
        v-if="modelLabel"
        variant="secondary"
        class="hidden sm:inline-flex text-xs ml-2"
      >
        {{ modelLabel }}
      </Badge>
      <div class="ml-auto flex items-center gap-2">
        <Badge v-if="gen.isGenerating" variant="default" class="text-xs">
          Generating...
        </Badge>
      </div>
      <Separator
        orientation="vertical"
        class="mx-2 data-[orientation=vertical]:h-4"
      />
      <SidebarTrigger class="ml-1" />
    </div>
  </header>
</template>
