import { defineStore } from 'pinia'
import { ref, computed, watch } from 'vue'
import { toast } from 'vue-sonner'
import type { GeneratedImage, GenerationParams } from '@/types'
import { useHistoryStore } from './history'

export type PersistedKey = keyof GenerationParams

export const PERSISTABLE_FIELDS: {
  key: PersistedKey
  label: string
  group: string
}[] = [
  { key: 'prompt', label: 'Prompt', group: 'Prompts' },
  { key: 'negativePrompt', label: 'Negative Prompt', group: 'Prompts' },
  { key: 'modelPath', label: 'Model', group: 'Models' },
  { key: 'diffusionModelPath', label: 'Diffusion Model', group: 'Models' },
  { key: 'vaePath', label: 'VAE', group: 'Models' },
  { key: 'taesdPath', label: 'TAESD (live preview)', group: 'Models' },
  { key: 'loraModelDir', label: 'LoRA Directory', group: 'Models' },
  { key: 'llmPath', label: 'LLM Path', group: 'Models' },

  { key: 'width', label: 'Width', group: 'Size' },
  { key: 'height', label: 'Height', group: 'Size' },

  { key: 'steps', label: 'Steps', group: 'Sampling' },
  { key: 'cfgScale', label: 'CFG Scale', group: 'Sampling' },
  { key: 'guidance', label: 'Guidance', group: 'Sampling' },
  { key: 'sampler', label: 'Sampler', group: 'Sampling' },
  { key: 'scheduler', label: 'Scheduler', group: 'Sampling' },
  { key: 'seed', label: 'Seed', group: 'Sampling' },

  { key: 'strength', label: 'Strength (img2img)', group: 'Advanced' },
  { key: 'batchCount', label: 'Batch Count', group: 'Advanced' },
  { key: 'clipSkip', label: 'CLIP Skip', group: 'Advanced' },
  { key: 'vaeTiling', label: 'VAE Tiling', group: 'Advanced' },
  { key: 'flashAttn', label: 'Flash Attention', group: 'Advanced' },
  { key: 'previewMethod', label: 'Preview Method', group: 'Advanced' },
  { key: 'previewInterval', label: 'Preview Interval', group: 'Advanced' },
]

const OPTIONAL_NONE_KEYS: PersistedKey[] = [
  'diffusionModelPath',
  'vaePath',
  'taesdPath',
]

const DEFAULT_PERSISTED_KEYS: PersistedKey[] = PERSISTABLE_FIELDS.map(field => field.key)
const PERSISTABLE_KEY_SET = new Set<PersistedKey>(DEFAULT_PERSISTED_KEYS)

const STORAGE_KEY = 'sd.cpp.studio.generationConfig'
const PERSIST_KEYS_STORAGE_KEY = 'sd.cpp.studio.persistedKeys'

const DEFAULT_PARAMS: GenerationParams = {
  prompt: '',
  negativePrompt: '',
  modelPath: '',
  diffusionModelPath: 'none',
  vaePath: 'none',
  taesdPath: 'none',
  loraModelDir: '',
  llmPath: '',
  width: 768,
  height: 768,
  steps: 25,
  cfgScale: 7.0,
  guidance: 3.5,
  seed: -1,
  sampler: 'euler',
  scheduler: 'default',
  strength: 0.75,
  batchCount: 1,
  clipSkip: -1,
  vaeTiling: false,
  flashAttn: false,
  previewMethod: 'none',
  previewInterval: 1,
}

export const useGenerationStore = defineStore('generation', () => {
  // Generation parameters
  const prompt = ref(DEFAULT_PARAMS.prompt)
  const negativePrompt = ref(DEFAULT_PARAMS.negativePrompt)
  const modelPath = ref(DEFAULT_PARAMS.modelPath)
  const diffusionModelPath = ref(DEFAULT_PARAMS.diffusionModelPath)
  const vaePath = ref(DEFAULT_PARAMS.vaePath)
  const taesdPath = ref(DEFAULT_PARAMS.taesdPath)
  const loraModelDir = ref(DEFAULT_PARAMS.loraModelDir)
  const llmPath = ref(DEFAULT_PARAMS.llmPath)
  const width = ref(DEFAULT_PARAMS.width)
  const height = ref(DEFAULT_PARAMS.height)
  const steps = ref(DEFAULT_PARAMS.steps)
  const cfgScale = ref(DEFAULT_PARAMS.cfgScale)
  const guidance = ref(DEFAULT_PARAMS.guidance)
  const seed = ref(DEFAULT_PARAMS.seed)
  const sampler = ref(DEFAULT_PARAMS.sampler)
  const scheduler = ref(DEFAULT_PARAMS.scheduler)
  const strength = ref(DEFAULT_PARAMS.strength)
  const batchCount = ref(DEFAULT_PARAMS.batchCount)
  const clipSkip = ref(DEFAULT_PARAMS.clipSkip)
  const vaeTiling = ref(DEFAULT_PARAMS.vaeTiling)
  const flashAttn = ref(DEFAULT_PARAMS.flashAttn)
  const previewMethod = ref(DEFAULT_PARAMS.previewMethod)
  const previewInterval = ref(DEFAULT_PARAMS.previewInterval)

  const persistedKeys = ref<PersistedKey[]>([...DEFAULT_PERSISTED_KEYS])
  const persistKeysHydrated = ref(false)
  const hasHydrated = ref(false)
  let persistTimer: number | null = null
  let cancelToastShown = false

  // img2img
  const initImage = ref<File | null>(null)
  const initImagePreview = ref<string | null>(null)

  // Generation state
  const isGenerating = ref(false)
  const progressStep = ref(0)
  const progressSteps = ref(0)
  const progressTime = ref(0)
  const previewImage = ref<string | null>(null)
  const currentResults = ref<GeneratedImage[]>([])
  const error = ref<string | null>(null)

  // Internal abort controller
  let abortController: AbortController | null = null

  // Getters
  const progressPercent = computed(() =>
    progressSteps.value > 0 ? Math.round((progressStep.value / progressSteps.value) * 100) : 0
  )

  const canGenerate = computed(() => prompt.value.trim() !== '' && !isGenerating.value)

  const isImg2Img = computed(() => initImage.value !== null)

  const persistedKeySet = computed(() => new Set(persistedKeys.value))

  const persistableRefMap: Record<PersistedKey, any> = {
    prompt,
    negativePrompt,
    modelPath,
    diffusionModelPath,
    vaePath,
    taesdPath,
    loraModelDir,
    llmPath,
    width,
    height,
    steps,
    cfgScale,
    guidance,
    seed,
    sampler,
    scheduler,
    strength,
    batchCount,
    clipSkip,
    vaeTiling,
    flashAttn,
    previewMethod,
    previewInterval,
  }

  // Actions
  function setInitImage(file: File) {
    initImage.value = file
    const reader = new FileReader()
    reader.onload = (e) => {
      initImagePreview.value = e.target?.result as string
    }
    reader.readAsDataURL(file)
  }

  function clearInitImage() {
    initImage.value = null
    initImagePreview.value = null
  }

  function resetParams() {
    Object.assign(
      {
        prompt, negativePrompt, modelPath, diffusionModelPath, vaePath,
        taesdPath, loraModelDir, llmPath, width, height, steps, cfgScale,
        guidance, seed, sampler, scheduler, strength, batchCount, clipSkip,
        vaeTiling, flashAttn, previewMethod, previewInterval,
      },
      Object.fromEntries(
        Object.entries(DEFAULT_PARAMS).map(([k, v]) => {
          const refMap: Record<string, any> = {
            prompt, negativePrompt, modelPath, diffusionModelPath, vaePath,
            taesdPath, loraModelDir, llmPath, width, height, steps, cfgScale,
            guidance, seed, sampler, scheduler, strength, batchCount, clipSkip,
            vaeTiling, flashAttn, previewMethod, previewInterval,
          }
          if (refMap[k]) refMap[k].value = v
          return [k, v]
        })
      )
    )
    clearInitImage()
  }

  function applyConfig(config: Record<string, unknown>) {
    const map: Record<string, any> = {
      width, height, steps, cfg_scale: cfgScale, guidance, seed,
      sampler, scheduler, strength, batch_count: batchCount,
      clip_skip: clipSkip, vae_tiling: vaeTiling, flash_attn: flashAttn,
      preview_method: previewMethod, preview_interval: previewInterval,
    }
    for (const [key, refVal] of Object.entries(map)) {
      if (key in config && config[key] !== undefined) {
        refVal.value = config[key]
      }
    }
  }

  function normalizePersistedKeys(raw: unknown): PersistedKey[] | null {
    if (!Array.isArray(raw)) return null
    const seen = new Set<PersistedKey>()
    const normalized: PersistedKey[] = []
    for (const item of raw) {
      if (typeof item !== 'string') continue
      if (!PERSISTABLE_KEY_SET.has(item as PersistedKey)) continue
      const key = item as PersistedKey
      if (!seen.has(key)) {
        seen.add(key)
        normalized.push(key)
      }
    }
    return normalized
  }

  function applySavedPersistKeys() {
    if (typeof window === 'undefined') {
      persistKeysHydrated.value = true
      return
    }
    try {
      const raw = window.localStorage.getItem(PERSIST_KEYS_STORAGE_KEY)
      if (!raw) {
        persistKeysHydrated.value = true
        return
      }
      const parsed = JSON.parse(raw)
      const normalized = normalizePersistedKeys(parsed)
      if (normalized !== null) {
        persistedKeys.value = normalized
      }
    } catch {
      // ignore corrupted local storage
    } finally {
      persistKeysHydrated.value = true
    }
  }

  function savePersistedKeys() {
    if (typeof window === 'undefined') return
    try {
      window.localStorage.setItem(
        PERSIST_KEYS_STORAGE_KEY,
        JSON.stringify(persistedKeys.value)
      )
    } catch {
      // ignore storage errors
    }
  }

  function setPersistedKeys(keys: PersistedKey[]) {
    const normalized = normalizePersistedKeys(keys) ?? []
    persistedKeys.value = normalized
  }

  function togglePersistedKey(key: PersistedKey, enabled?: boolean) {
    const current = new Set(persistedKeys.value)
    const shouldEnable = enabled ?? !current.has(key)
    if (shouldEnable) {
      current.add(key)
    } else {
      current.delete(key)
    }
    persistedKeys.value = Array.from(current).filter(item => PERSISTABLE_KEY_SET.has(item))
  }

  function resetPersistedKeys() {
    persistedKeys.value = [...DEFAULT_PERSISTED_KEYS]
  }

  function isPersistedKey(key: PersistedKey) {
    return persistedKeySet.value.has(key)
  }

  function applySavedConfig() {
    if (!persistKeysHydrated.value) {
      applySavedPersistKeys()
    }
    if (typeof window === 'undefined') {
      hasHydrated.value = true
      return
    }

    try {
      const raw = window.localStorage.getItem(STORAGE_KEY)
      if (!raw) {
        hasHydrated.value = true
        return
      }

      const saved = JSON.parse(raw) as Partial<GenerationParams> | null
      if (!saved || typeof saved !== 'object') {
        hasHydrated.value = true
        return
      }

      for (const [key, refVal] of Object.entries(persistableRefMap)) {
        if (!isPersistedKey(key as PersistedKey)) continue
        if (key in saved && saved[key as keyof GenerationParams] !== undefined) {
          const rawValue = saved[key as keyof GenerationParams]
          if (OPTIONAL_NONE_KEYS.includes(key as PersistedKey) && (!rawValue || rawValue === 'none')) {
            refVal.value = 'none'
          } else {
            refVal.value = rawValue
          }
        }
      }
    } catch {
      // ignore corrupted local storage
    } finally {
      hasHydrated.value = true
    }
  }

  function snapshotPersistedConfig(): Partial<GenerationParams> {
    const snapshot: Partial<GenerationParams> = {}
    for (const [key, refVal] of Object.entries(persistableRefMap)) {
      if (!isPersistedKey(key as PersistedKey)) continue
      if (
        OPTIONAL_NONE_KEYS.includes(key as PersistedKey)
        && (!refVal.value || refVal.value === 'none')
      ) {
        snapshot[key as PersistedKey] = 'none'
      } else {
        snapshot[key as PersistedKey] = refVal.value
      }
    }
    return snapshot
  }

  function schedulePersist() {
    if (!hasHydrated.value || !persistKeysHydrated.value || typeof window === 'undefined') return
    if (persistTimer !== null) {
      window.clearTimeout(persistTimer)
    }
    persistTimer = window.setTimeout(() => {
      try {
        const data = snapshotPersistedConfig()
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(data))
      } catch {
        // ignore storage errors
      }
    }, 300)
  }

  function notifyCancelled(message?: string) {
    if (cancelToastShown) return
    cancelToastShown = true
    toast.error('Generation stopped', {
      description: message || 'Please reload the model before generating again.',
    })
  }

  function isCancelMessage(message: string) {
    const normalized = message.toLowerCase()
    return normalized.includes('cancel')
  }

  watch(
    () => snapshotPersistedConfig(),
    () => schedulePersist(),
    { deep: true }
  )

  watch(
    () => persistedKeys.value,
    () => savePersistedKeys(),
    { deep: true }
  )

  function applyCurrentModels(config: Record<string, string>) {
    const map: Record<string, any> = {
      model_path: modelPath, diffusion_model_path: diffusionModelPath,
      vae_path: vaePath, taesd_path: taesdPath,
      lora_model_dir: loraModelDir, llm_path: llmPath,
    }
    for (const [key, refVal] of Object.entries(map)) {
      if (key in config) {
        let val = config[key]
        if (!val && ['diffusion_model_path', 'vae_path', 'taesd_path'].includes(key)) {
            val = 'none'
        }
        refVal.value = val
      }
    }
  }

  function loadParams(params: GenerationParams) {
    prompt.value = params.prompt
    negativePrompt.value = params.negativePrompt
    modelPath.value = params.modelPath
    diffusionModelPath.value = params.diffusionModelPath
    vaePath.value = params.vaePath
    taesdPath.value = params.taesdPath
    loraModelDir.value = params.loraModelDir
    llmPath.value = params.llmPath
    width.value = params.width
    height.value = params.height
    steps.value = params.steps
    cfgScale.value = params.cfgScale
    guidance.value = params.guidance
    seed.value = params.seed
    sampler.value = params.sampler
    scheduler.value = params.scheduler
    strength.value = params.strength
    batchCount.value = params.batchCount
    clipSkip.value = params.clipSkip
    vaeTiling.value = params.vaeTiling
    flashAttn.value = params.flashAttn
    previewMethod.value = params.previewMethod
    previewInterval.value = params.previewInterval
  }

  function currentParams(): GenerationParams {
    return {
      prompt: prompt.value,
      negativePrompt: negativePrompt.value,
      modelPath: modelPath.value,
      diffusionModelPath: diffusionModelPath.value,
      vaePath: vaePath.value,
      taesdPath: taesdPath.value,
      loraModelDir: loraModelDir.value,
      llmPath: llmPath.value,
      width: width.value,
      height: height.value,
      steps: steps.value,
      cfgScale: cfgScale.value,
      guidance: guidance.value,
      seed: seed.value,
      sampler: sampler.value,
      scheduler: scheduler.value,
      strength: strength.value,
      batchCount: batchCount.value,
      clipSkip: clipSkip.value,
      vaeTiling: vaeTiling.value,
      flashAttn: flashAttn.value,
      previewMethod: previewMethod.value,
      previewInterval: previewInterval.value,
    }
  }

  async function generate() {
    if (!canGenerate.value) return

    isGenerating.value = true
    error.value = null
    cancelToastShown = false
    progressStep.value = 0
    progressSteps.value = 0
    progressTime.value = 0
    previewImage.value = null
    currentResults.value = []

    const formData = new FormData()
    formData.append('prompt', prompt.value)
    formData.append('negative_prompt', negativePrompt.value)
    formData.append('model_path', modelPath.value)
    formData.append('diffusion_model_path', diffusionModelPath.value)
    formData.append('vae_path', vaePath.value)
    formData.append('taesd_path', taesdPath.value)
    formData.append('lora_model_dir', loraModelDir.value)
    formData.append('llm_path', llmPath.value)
    formData.append('width', String(width.value))
    formData.append('height', String(height.value))
    formData.append('steps', String(steps.value))
    formData.append('cfg_scale', String(cfgScale.value))
    formData.append('guidance', String(guidance.value))
    formData.append('seed', String(seed.value))
    formData.append('sampler', sampler.value)
    formData.append('scheduler', scheduler.value)
    formData.append('strength', String(strength.value))
    formData.append('batch_count', String(batchCount.value))
    formData.append('clip_skip', String(clipSkip.value))
    formData.append('vae_tiling', String(vaeTiling.value))
    formData.append('flash_attn', String(flashAttn.value))
    formData.append('preview_method', previewMethod.value)
    formData.append('preview_interval', String(previewInterval.value))

    if (initImage.value) {
      formData.append('init_image', initImage.value)
    }

    abortController = new AbortController()

    try {
      const response = await fetch('/api/generate', {
        method: 'POST',
        body: formData,
        signal: abortController.signal,
      })

      if (!response.ok) {
        const text = await response.text()
        throw new Error(`HTTP ${response.status}: ${text}`)
      }

      const reader = response.body!.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n\n')
        buffer = lines.pop() || ''

        for (const block of lines) {
          if (!block.trim() || block.trim() === ':') continue

          let eventType = 'message'
          let data = ''

          for (const line of block.split('\n')) {
            if (line.startsWith('event: ')) {
              eventType = line.slice(7).trim()
            } else if (line.startsWith('data: ')) {
              data = line.slice(6)
            }
          }

          if (!data) continue

          try {
            const parsed = JSON.parse(data)

            switch (eventType) {
              case 'progress':
                progressStep.value = parsed.step
                progressSteps.value = parsed.steps
                progressTime.value = parsed.time
                break

              case 'preview':
                previewImage.value = parsed.image
                break

              case 'result': {
                const images: GeneratedImage[] = parsed
                currentResults.value = images
                const history = useHistoryStore()
                history.addEntry(images, currentParams())
                isGenerating.value = false
                break
              }

              case 'error':
                if (isCancelMessage(parsed.message || '')) {
                  error.value = null
                  notifyCancelled(parsed.message)
                } else {
                  error.value = parsed.message
                }
                isGenerating.value = false
                break
            }
          } catch {
            // ignore parse errors for keepalive comments
          }
        }
      }
    } catch (e: unknown) {
      if (e instanceof DOMException && e.name === 'AbortError') {
        notifyCancelled('Please reload the model before generating again.')
      } else {
        error.value = e instanceof Error ? e.message : String(e)
      }
    } finally {
      isGenerating.value = false
      abortController = null
    }
  }

  function cancelGeneration() {
    if (abortController) {
      abortController.abort()
      abortController = null
    }
    isGenerating.value = false
    progressStep.value = 0
    progressSteps.value = 0
    progressTime.value = 0
    previewImage.value = null
    error.value = null
    notifyCancelled('Please reload the model before generating again.')
    fetch('/api/cancel', { method: 'POST' }).catch(() => {
      // optional: backend may be offline
    })
  }

  return {
    // Params
    prompt, negativePrompt, modelPath, diffusionModelPath, vaePath,
    taesdPath, loraModelDir, llmPath, width, height, steps, cfgScale,
    guidance, seed, sampler, scheduler, strength, batchCount, clipSkip,
    vaeTiling, flashAttn, previewMethod, previewInterval,
    // img2img
    initImage, initImagePreview,
    // State
    isGenerating, progressStep, progressSteps, progressTime,
    previewImage, currentResults, error,
    // Getters
    progressPercent, canGenerate, isImg2Img,
    // Actions
    generate, cancelGeneration, setInitImage, clearInitImage,
    resetParams, applyConfig, applyCurrentModels, loadParams, currentParams,
    applySavedConfig, applySavedPersistKeys,
    // Persist settings
    persistedKeys, setPersistedKeys, togglePersistedKey, resetPersistedKeys, isPersistedKey,
  }
})
