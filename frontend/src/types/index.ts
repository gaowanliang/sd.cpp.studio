export interface ModelInfo {
  name: string
  path: string
  size_mb: number
}

export interface GeneratedImage {
  id: string
  image: string
  width: number
  height: number
  seed: number
  steps: number
  sampler: string
  prompt: string
}

export interface GenerationParams {
  prompt: string
  negativePrompt: string
  modelPath: string
  diffusionModelPath: string
  vaePath: string
  taesdPath: string
  loraModelDir: string
  llmPath: string
  width: number
  height: number
  steps: number
  cfgScale: number
  guidance: number
  seed: number
  sampler: string
  scheduler: string
  strength: number
  batchCount: number
  clipSkip: number
  vaeTiling: boolean
  flashAttn: boolean
  previewMethod: string
  previewInterval: number
}

export interface HistoryEntry {
  id: string
  images: GeneratedImage[]
  params: GenerationParams
  timestamp: number
}

export interface SSEProgressEvent {
  step: number
  steps: number
  time: number
}

export interface SSEPreviewEvent {
  step: number
  image: string
}

export interface SSEErrorEvent {
  message: string
}
