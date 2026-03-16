import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { GeneratedImage, GenerationParams, HistoryEntry } from '@/types'

export const useHistoryStore = defineStore('history', () => {
  const entries = ref<HistoryEntry[]>([])

  const sortedEntries = computed(() =>
    [...entries.value].sort((a, b) => b.timestamp - a.timestamp)
  )

  const totalImages = computed(() =>
    entries.value.reduce((sum, e) => sum + e.images.length, 0)
  )

  function addEntry(images: GeneratedImage[], params: GenerationParams) {
    const id = crypto.randomUUID().slice(0, 12)
    entries.value.unshift({
      id,
      images,
      params: { ...params },
      timestamp: Date.now(),
    })
  }

  function removeEntry(id: string) {
    entries.value = entries.value.filter(e => e.id !== id)
  }

  function clearAll() {
    entries.value = []
  }

  return {
    entries,
    sortedEntries,
    totalImages,
    addEntry,
    removeEntry,
    clearAll,
  }
})
