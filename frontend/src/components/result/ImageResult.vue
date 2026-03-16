<script setup lang="ts">
import { Card, CardContent, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger
} from "@/components/ui/tooltip";
import type { GeneratedImage } from "@/types";
import { useGenerationStore } from "@/stores/generation";
import { computed } from "vue";
import { IconDownload, IconPhotoUp, IconMaximize } from "@tabler/icons-vue";
import PluginActions from "./PluginActions.vue";

const props = defineProps<{
  image: GeneratedImage;
  compact?: boolean;
}>();

const emit = defineEmits<{
  "view-full": [image: GeneratedImage];
}>();

const gen = useGenerationStore();

const cardStyle = computed(() => {
  if (!props.compact) return undefined;
  const maxWidth = props.image.width ? `${props.image.width}px` : "512px";
  return {
    maxWidth,
    width: "100%",
  } as Record<string, string>;
});

function download() {
  const link = document.createElement("a");
  link.href = props.image.image;
  link.download = `sd-${props.image.id}.png`;
  link.click();
}

function sendToImg2Img() {
  fetch(props.image.image)
    .then((r) => r.blob())
    .then((blob) => {
      const file = new File([blob], `${props.image.id}.png`, {
        type: "image/png"
      });
      gen.setInitImage(file);
    });
}
</script>

<template>
  <Card class="overflow-hidden w-full" :style="cardStyle">
    <CardContent class="p-0">
      <img
        :src="image.image"
        :alt="image.prompt"
        class="w-full cursor-pointer object-contain"
        @click="emit('view-full', image)"
      />
    </CardContent>
    <CardFooter class="flex items-center justify-between p-2 gap-1">
      <div class="flex items-center gap-1 flex-wrap">
        <Badge variant="secondary" class="text-[10px]">{{ image.seed }}</Badge>
        <Badge variant="secondary" class="text-[10px]"
          >{{ image.steps }}steps</Badge
        >
        <Badge variant="secondary" class="text-[10px]">{{
          image.sampler
        }}</Badge>
      </div>
      <div class="flex items-center gap-0.5">
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger as-child>
              <Button
                variant="ghost"
                size="icon"
                class="size-7"
                @click="download"
              >
                <IconDownload class="size-3.5" />
              </Button>
            </TooltipTrigger>
            <TooltipContent><p>Download</p></TooltipContent>
          </Tooltip>
        </TooltipProvider>
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger as-child>
              <Button
                variant="ghost"
                size="icon"
                class="size-7"
                @click="sendToImg2Img"
              >
                <IconPhotoUp class="size-3.5" />
              </Button>
            </TooltipTrigger>
            <TooltipContent><p>Send to img2img</p></TooltipContent>
          </Tooltip>
        </TooltipProvider>
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger as-child>
              <Button
                variant="ghost"
                size="icon"
                class="size-7"
                @click="emit('view-full', image)"
              >
                <IconMaximize class="size-3.5" />
              </Button>
            </TooltipTrigger>
            <TooltipContent><p>View full size</p></TooltipContent>
          </Tooltip>
        </TooltipProvider>
        <PluginActions :image="image" />
      </div>
    </CardFooter>
  </Card>
</template>
