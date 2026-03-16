<script setup lang="ts">
import { ref, computed } from 'vue'
import { Label } from '@/components/ui/label'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useGenerationStore } from '@/stores/generation'
import { useModelsStore } from '@/stores/models'
import { submitLoadModel } from '@/composables/useApi'
import { toast } from 'vue-sonner'
import { IconRefresh } from '@tabler/icons-vue'

const gen = useGenerationStore()
const models = useModelsStore()

const isLoading = ref(false)

const MODEL_EXT_RE = /\.(safetensors|ckpt|gguf|bin|pt|pth)$/i
const diffusionOptions = computed(() =>
  models.unetOptions.length ? models.unetOptions : models.sdModelOptions
)

const isRefreshing = ref(false)

async function refreshModels() {
  if (isRefreshing.value) return
  isRefreshing.value = true
  await models.fetchModels()
  if (models.error) {
    toast.error('Refresh failed', {
      description: models.error,
    })
  } else {
    toast('Models refreshed', {
      description: 'Model list has been updated.',
    })
  }
  isRefreshing.value = false
}

function fileStemFromPath(value: string) {
  if (!value) return ''
  const normalized = value.replace(/\\/g, '/')
  const baseName = normalized.split('/').pop() || normalized
  return baseName.replace(MODEL_EXT_RE, '')
}

async function loadModel() {
  isLoading.value = true
  try {
    const res = await submitLoadModel({
      model_path: gen.modelPath,
      diffusion_model_path: gen.diffusionModelPath === 'none' ? '' : gen.diffusionModelPath,
      vae_path: gen.vaePath === 'none' ? '' : gen.vaePath,
      taesd_path: gen.taesdPath === 'none' ? '' : gen.taesdPath,
      llm_path: gen.llmPath === 'none' ? '' : gen.llmPath,
    })
    gen.applyCurrentModels(res.current_config)
    toast('Model Loaded', {
      description: 'The model has been successfully loaded.',
    })
  } catch (e: any) {
    toast.error('Error', {
      description: e.message || String(e),
    })
  } finally {
    isLoading.value = false
  }
}
</script>

<template>
  <div class="grid gap-3">
    <!-- SD Model -->
    <div class="grid gap-1.5">
      <div class="flex items-center justify-between">
        <Label class="text-xs text-muted-foreground">Model</Label>
        <Button
          variant="ghost"
          size="icon-sm"
          class="size-6"
          :disabled="isRefreshing || models.isLoading"
          @click="refreshModels"
          aria-label="Rescan models"
          title="Rescan models"
        >
          <IconRefresh class="size-3" />
        </Button>
      </div>
      <Select v-model="gen.modelPath">
        <SelectTrigger class="w-full text-xs">
          <SelectValue placeholder="Select a model...">
            {{ models.sdModelOptions.find(o => o.value === gen.modelPath)?.label || fileStemFromPath(gen.modelPath) || 'Select a model...' }}
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          <SelectItem
            v-for="opt in models.sdModelOptions"
            :key="opt.value"
            :value="opt.value"
            class="text-xs"
          >
            {{ opt.label }}
          </SelectItem>
        </SelectContent>
      </Select>
    </div>

    <!-- Diffusion Model (UNet/DiT for split weights) -->
    <div class="grid gap-1.5">
      <Label class="text-xs text-muted-foreground">Diffusion (UNet/DiT)</Label>
      <Select v-model="gen.diffusionModelPath">
        <SelectTrigger class="w-full text-xs">
          <SelectValue placeholder="None (use main model)">
            {{ gen.diffusionModelPath === 'none'
              ? 'None'
              : (diffusionOptions.find(o => o.value === gen.diffusionModelPath)?.label
                || fileStemFromPath(gen.diffusionModelPath)) }}
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="none" class="text-xs">None</SelectItem>
          <SelectItem
            v-for="opt in diffusionOptions"
            :key="opt.value"
            :value="opt.value"
            class="text-xs"
          >
            {{ opt.label }}
          </SelectItem>
        </SelectContent>
      </Select>
    </div>

    <!-- VAE -->
    <div class="grid gap-1.5">
      <Label class="text-xs text-muted-foreground">VAE</Label>
      <Select v-model="gen.vaePath">
        <SelectTrigger class="w-full text-xs">
          <SelectValue placeholder="None (built-in)">
            {{ gen.vaePath === 'none' ? 'None' : (models.vaeOptions.find(o => o.value === gen.vaePath)?.label || fileStemFromPath(gen.vaePath)) }}
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          <SelectItem
            v-for="opt in models.vaeOptions"
            :key="opt.value"
            :value="opt.value"
            class="text-xs"
          >
            {{ opt.label }}
          </SelectItem>
        </SelectContent>
      </Select>
    </div>

    <!-- TAESD (for live preview) -->
    <div class="grid gap-1.5">
      <Label class="text-xs text-muted-foreground">TAESD (live preview)</Label>
      <Select v-model="gen.taesdPath">
        <SelectTrigger class="w-full text-xs">
          <SelectValue placeholder="None (no live preview)">
            {{ gen.taesdPath === 'none' ? 'None' : (models.sdModelOptions.find(o => o.value === gen.taesdPath)?.label || fileStemFromPath(gen.taesdPath)) }}
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="none" class="text-xs">None</SelectItem>
          <SelectItem
            v-for="opt in models.sdModelOptions"
            :key="opt.value"
            :value="opt.value"
            class="text-xs"
          >
            {{ opt.label }}
          </SelectItem>
        </SelectContent>
      </Select>
    </div>

    <!-- Text Encoder / LLM -->
    <div class="grid gap-1.5">
      <Label class="text-xs text-muted-foreground">Text Encoder (LLM)</Label>
      <Select v-model="gen.llmPath">
        <SelectTrigger class="w-full text-xs">
          <SelectValue placeholder="None">
            {{ (gen.llmPath && gen.llmPath !== 'none') ? (models.textEncoderOptions.find(o => o.value === gen.llmPath)?.label || fileStemFromPath(gen.llmPath)) : 'None' }}
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="none" class="text-xs">None</SelectItem>
          <SelectItem
            v-for="opt in models.textEncoderOptions"
            :key="opt.value"
            :value="opt.value"
            class="text-xs"
          >
            {{ opt.label }}
          </SelectItem>
        </SelectContent>
      </Select>
    </div>

    <!-- Action -->
    <div class="pt-2">
      <Button 
        variant="secondary" 
        class="w-full text-xs h-8" 
        :disabled="isLoading || !gen.modelPath"
        @click="loadModel"
      >
        <span v-if="isLoading">Loading...</span>
        <span v-else>Load Selected Models</span>
      </Button>
    </div>
  </div>
</template>
