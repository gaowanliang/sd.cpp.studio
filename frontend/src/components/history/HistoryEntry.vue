<script setup lang="ts">
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import type { HistoryEntry } from "@/types";
import { useGenerationStore } from "@/stores/generation";
import { useHistoryStore } from "@/stores/history";
import { IconRefresh, IconTrash } from "@tabler/icons-vue";

const props = defineProps<{
  entry: HistoryEntry;
}>();

const gen = useGenerationStore();
const history = useHistoryStore();

function reloadParams() {
  gen.loadParams(props.entry.params);
}

function formatTime(ts: number) {
  return new Date(ts).toLocaleTimeString();
}

const firstImage = props.entry.images[0];
const promptPreview =
  props.entry.params.prompt.length > 80
    ? props.entry.params.prompt.slice(0, 80) + "..."
    : props.entry.params.prompt;
</script>

<template>
  <Card class="overflow-hidden">
    <CardContent class="flex gap-3 p-3">
      <!-- Thumbnail -->
      <div v-if="firstImage" class="shrink-0">
        <img
          :src="firstImage.image"
          alt="Thumbnail"
          class="size-16 rounded-md object-cover"
        />
      </div>

      <!-- Info -->
      <div class="flex-1 min-w-0 grid gap-1">
        <p class="text-sm truncate">{{ promptPreview }}</p>
        <div class="flex items-center gap-1 flex-wrap">
          <Badge variant="secondary" class="text-[10px]"
            >{{ entry.params.steps }} steps</Badge
          >
          <Badge variant="secondary" class="text-[10px]">{{
            entry.params.sampler
          }}</Badge>
          <Badge variant="secondary" class="text-[10px]"
            >{{ entry.images.length }} img</Badge
          >
          <span class="text-[10px] text-muted-foreground">{{
            formatTime(entry.timestamp)
          }}</span>
        </div>
      </div>

      <!-- Actions -->
      <div class="flex flex-col gap-1 shrink-0">
        <Button
          variant="ghost"
          size="icon"
          class="size-7"
          @click="reloadParams"
        >
          <IconRefresh class="size-3.5" />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          class="size-7"
          @click="history.removeEntry(entry.id)"
        >
          <IconTrash class="size-3.5" />
        </Button>
      </div>
    </CardContent>
  </Card>
</template>
