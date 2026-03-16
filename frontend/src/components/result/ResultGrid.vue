<script setup lang="ts">
import ImageResult from './ImageResult.vue'
import type { GeneratedImage } from '@/types'

defineProps<{
  images: GeneratedImage[]
}>()

const emit = defineEmits<{
  'view-full': [image: GeneratedImage]
}>()
</script>

<template>
  <div
    :class="images.length > 1
      ? 'grid gap-3 grid-cols-2'
      : 'flex w-full justify-center'"
  >
    <ImageResult
      v-for="img in images"
      :key="img.id"
      :image="img"
      :compact="images.length === 1"
      @view-full="emit('view-full', $event)"
    />
  </div>
</template>
