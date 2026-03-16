<script setup lang="ts">
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from '@/components/ui/dialog'
import type { GeneratedImage } from '@/types'
import { computed } from 'vue'

const props = defineProps<{
  image: GeneratedImage | null
}>()

const emit = defineEmits<{
  close: []
}>()

const isOpen = computed({
  get: () => props.image !== null,
  set: (val) => { if (!val) emit('close') },
})
</script>

<template>
  <Dialog v-model:open="isOpen">
    <DialogContent class="max-w-[90vw] max-h-[90vh] p-0 overflow-hidden">
      <DialogTitle class="sr-only">Image Preview</DialogTitle>
      <img
        v-if="image"
        :src="image.image"
        :alt="image.prompt"
        class="w-full h-full object-contain"
      />
    </DialogContent>
  </Dialog>
</template>
