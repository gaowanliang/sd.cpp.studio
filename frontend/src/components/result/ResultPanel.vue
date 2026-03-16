<script setup lang="ts">
import GenerationProgress from "./GenerationProgress.vue";
import ResultGrid from "./ResultGrid.vue";
import ImageLightbox from "@/components/shared/ImageLightbox.vue";
import { useGenerationStore } from "@/stores/generation";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ref } from "vue";
import type { GeneratedImage } from "@/types";
import { IconPhoto } from "@tabler/icons-vue";

const gen = useGenerationStore();
const lightboxImage = ref<GeneratedImage | null>(null);

function viewFull(image: GeneratedImage) {
  lightboxImage.value = image;
}
</script>

<template>
  <div class="grid gap-4">
    <GenerationProgress />

    <!-- Error -->
    <Alert v-if="gen.error" variant="destructive">
      <AlertDescription>{{ gen.error }}</AlertDescription>
    </Alert>

    <!-- Results -->
    <ResultGrid
      v-if="gen.currentResults.length > 0"
      :images="gen.currentResults"
      @view-full="viewFull"
    />

    <!-- Empty state -->
    <div
      v-if="!gen.isGenerating && gen.currentResults.length === 0 && !gen.error"
      class="flex flex-col items-center justify-center gap-3 py-16 text-muted-foreground"
    >
      <IconPhoto class="size-12 opacity-30" />
      <p class="text-sm">Generated images will appear here</p>
    </div>

    <ImageLightbox :image="lightboxImage" @close="lightboxImage = null" />
  </div>
</template>
