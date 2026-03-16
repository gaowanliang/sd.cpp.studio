
<script setup lang="ts">
import { Button } from '@/components/ui/button'
import { useGenerationStore } from '@/stores/generation'
import { ref } from 'vue'
import { IconUpload, IconX } from '@tabler/icons-vue'

const gen = useGenerationStore()
const isDragging = ref(false)
const fileInput = ref<HTMLInputElement>()

function onDragOver(e: DragEvent) {
  e.preventDefault()
  isDragging.value = true
}

function onDragLeave() {
  isDragging.value = false
}

function onDrop(e: DragEvent) {
  e.preventDefault()
  isDragging.value = false
  const file = e.dataTransfer?.files[0]
  if (file && file.type.startsWith('image/')) {
    gen.setInitImage(file)
  }
}

function onFileSelect(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) {
    gen.setInitImage(file)
  }
  input.value = ''
}

function openFilePicker() {
  fileInput.value?.click()
}
</script>

<template>
  <div class="grid gap-1.5">
    <label class="text-xs font-medium text-muted-foreground">Init Image (img2img)</label>

    <!-- Preview -->
    <div v-if="gen.initImagePreview" class="relative">
      <img
        :src="gen.initImagePreview"
        alt="Init image"
        class="w-full rounded-md border object-contain max-h-48"
      />
      <Button
        variant="destructive"
        size="icon"
        class="absolute top-2 right-2 size-6"
        @click="gen.clearInitImage()"
      >
        <IconX class="size-3.5" />
      </Button>
    </div>

    <!-- Drop zone -->
    <div
      v-else
      class="flex flex-col items-center justify-center gap-2 rounded-md border-2 border-dashed p-6 cursor-pointer transition-colors"
      :class="isDragging ? 'border-primary bg-primary/5' : 'border-muted-foreground/25 hover:border-muted-foreground/50'"
      @dragover="onDragOver"
      @dragleave="onDragLeave"
      @drop="onDrop"
      @click="openFilePicker"
    >
      <IconUpload class="size-6 text-muted-foreground" />
      <p class="text-xs text-muted-foreground text-center">
        Drop an image here or click to browse
      </p>
    </div>

    <input
      ref="fileInput"
      type="file"
      accept="image/*"
      class="hidden"
      @change="onFileSelect"
    />
  </div>
</template>
