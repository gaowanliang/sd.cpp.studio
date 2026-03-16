import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { ModelInfo } from '@/types'
import { fetchModels as apiFetchModels } from '@/composables/useApi'

export const useModelsStore = defineStore('models', () => {
  const sdModels = ref<ModelInfo[]>([])
  const unets = ref<ModelInfo[]>([])
  const textEncoders = ref<ModelInfo[]>([])
  const vaes = ref<ModelInfo[]>([])
  const loras = ref<ModelInfo[]>([])
  const isLoading = ref(false)
  const error = ref<string | null>(null)

  const sdModelOptions = computed(() =>
    sdModels.value.map(m => ({ label: `${m.name} (${m.size_mb} MB)`, value: m.path }))
  )

  const unetOptions = computed(() =>
    unets.value.map(m => ({ label: `${m.name} (${m.size_mb} MB)`, value: m.path }))
  )

  const textEncoderOptions = computed(() =>
    textEncoders.value.map(m => ({ label: `${m.name} (${m.size_mb} MB)`, value: m.path }))
  )

  const vaeOptions = computed(() => [
    { label: 'None', value: 'none' },
    ...vaes.value.map(m => ({ label: `${m.name} (${m.size_mb} MB)`, value: m.path })),
  ])

  const loraOptions = computed(() =>
    loras.value.map(m => ({ label: `${m.name} (${m.size_mb} MB)`, value: m.path }))
  )

  async function fetchModels() {
    isLoading.value = true
    error.value = null
    try {
      const data = await apiFetchModels()
      sdModels.value = data.models
      unets.value = data.unets ?? []
      textEncoders.value = data.text_encoders ?? []
      vaes.value = data.vaes
      loras.value = data.loras
    } catch (e) {
      error.value = e instanceof Error ? e.message : String(e)
    } finally {
      isLoading.value = false
    }
  }

  return {
    sdModels,
    unets,
    textEncoders,
    vaes,
    loras,
    isLoading,
    error,
    sdModelOptions,
    unetOptions,
    textEncoderOptions,
    vaeOptions,
    loraOptions,
    fetchModels,
  }
})
