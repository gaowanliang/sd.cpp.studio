import { defineStore } from 'pinia'
import { ref } from 'vue'
import { toast } from 'vue-sonner'
import type { PluginMetadata, PluginActionSchema } from '@/types/plugin'
import { fetchPlugins, updatePluginConfig, invokePluginAction } from '@/composables/useApi'

export const usePluginStore = defineStore('plugins', () => {
  const plugins = ref<PluginMetadata[]>([])
  const loading = ref(false)

  async function load() {
    loading.value = true
    try {
      const data = await fetchPlugins()
      plugins.value = data.plugins
    } catch {
      // backend may not support plugins yet
    } finally {
      loading.value = false
    }
  }

  async function saveConfig(pluginName: string, config: Record<string, unknown>) {
    try {
      const data = await updatePluginConfig(pluginName, config)
      const p = plugins.value.find(item => item.name === pluginName)
      if (p) p.config = data.config
      toast.success('Plugin settings saved')
    } catch {
      toast.error('Failed to save plugin settings')
    }
  }

  async function runAction(
    pluginName: string,
    actionId: string,
    payload: Record<string, unknown>,
  ): Promise<Record<string, unknown>> {
    try {
      const result = await invokePluginAction(pluginName, actionId, payload)
      if (result.ok !== false) {
        toast.success('Action completed')
      } else {
        toast.error(String(result.error || 'Action failed'))
      }
      return result
    } catch {
      toast.error('Action failed')
      return { ok: false }
    }
  }

  function allActions(): { pluginName: string; action: PluginActionSchema }[] {
    const result: { pluginName: string; action: PluginActionSchema }[] = []
    for (const p of plugins.value) {
      if (!p.config.enabled) continue
      for (const action of p.actions) {
        result.push({ pluginName: p.name, action })
      }
    }
    return result
  }

  return { plugins, loading, load, saveConfig, runAction, allActions }
})
