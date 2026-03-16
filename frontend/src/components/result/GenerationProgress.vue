<script setup lang="ts">
import { Progress } from '@/components/ui/progress'
import { useGenerationStore } from '@/stores/generation'

const gen = useGenerationStore()
</script>

<template>
  <div v-if="gen.isGenerating || gen.previewImage" class="grid gap-3">
    <!-- Progress bar -->
    <div v-if="gen.isGenerating" class="grid gap-2">
      <div class="flex items-center justify-between text-xs text-muted-foreground">
        <span>Step {{ gen.progressStep }} / {{ gen.progressSteps || '...' }}</span>
        <span v-if="gen.progressTime > 0">{{ gen.progressTime }}s</span>
      </div>
      <Progress :model-value="gen.progressPercent" />
    </div>

    <!-- Preview image -->
    <div v-if="gen.previewImage" class="rounded-md border overflow-hidden">
      <img
        :src="gen.previewImage"
        alt="Generation preview"
        class="w-full object-contain"
      />
    </div>
  </div>
</template>
