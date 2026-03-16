<script setup lang="ts">
import { ref } from "vue";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger
} from "@/components/ui/tooltip";
import { usePluginStore } from "@/stores/plugins";
import type { GeneratedImage } from "@/types";
import { IconBrandTelegram } from "@tabler/icons-vue";

const props = defineProps<{
  image: GeneratedImage;
}>();

const pluginStore = usePluginStore();
const loadingAction = ref<string | null>(null);

const iconMap: Record<string, unknown> = {
  IconBrandTelegram,
};

async function runAction(pluginName: string, actionId: string) {
  loadingAction.value = `${pluginName}:${actionId}`;
  await pluginStore.runAction(pluginName, actionId, {
    image: props.image.image,
    prompt: props.image.prompt,
    id: props.image.id,
    seed: props.image.seed,
    steps: props.image.steps,
    sampler: props.image.sampler,
    width: props.image.width,
    height: props.image.height,
  });
  loadingAction.value = null;
}
</script>

<template>
  <template
    v-for="{ pluginName, action } in pluginStore.allActions()"
    :key="`${pluginName}:${action.id}`"
  >
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <Button
            variant="ghost"
            size="icon"
            class="size-7"
            :disabled="loadingAction === `${pluginName}:${action.id}`"
            @click="runAction(pluginName, action.id)"
          >
            <component
              :is="iconMap[action.icon] || IconBrandTelegram"
              class="size-3.5"
            />
          </Button>
        </TooltipTrigger>
        <TooltipContent>
          <p>{{ action.label }}</p>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  </template>
</template>
