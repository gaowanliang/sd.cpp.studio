<script setup lang="ts">
import { ref, onMounted } from 'vue'
import AppSidebar from '@/components/AppSidebar.vue'
import SiteHeader from '@/components/SiteHeader.vue'
import ResultPanel from '@/components/result/ResultPanel.vue'
import HistoryList from '@/components/history/HistoryList.vue'
import SettingsPanel from '@/components/settings/SettingsPanel.vue'
import DownloadsPage from '@/pages/Downloads.vue'
import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar'
import { useModelsStore } from '@/stores/models'
import { useGenerationStore } from '@/stores/generation'
import { usePluginStore } from '@/stores/plugins'
import { fetchConfig, fetchHealth } from '@/composables/useApi'

const modelsStore = useModelsStore()
const genStore = useGenerationStore()
const pluginStore = usePluginStore()

const currentView = ref<'generate' | 'history' | 'settings' | 'downloads'>('generate')

onMounted(async () => {
  modelsStore.fetchModels()
  pluginStore.load()
  try {
    const { config } = await fetchConfig()
    genStore.applyConfig(config)
  } catch {
    // Backend may not be running yet
  }
  genStore.applySavedPersistKeys()
  genStore.applySavedConfig()
  try {
    const health = await fetchHealth()
    if (health.model_loaded && health.current_config) {
      genStore.applyCurrentModels(health.current_config)
    }
  } catch {
    // optional
  }
})
</script>

<template>
  <SidebarProvider
    :style="{
      '--sidebar-width': 'calc(var(--spacing) * 90)',
      '--header-height': 'calc(var(--spacing) * 12)',
    }"
    class="app-frame md:flex-row-reverse"
  >
    <AppSidebar />
    <SidebarInset>
      <SiteHeader v-model="currentView" />
      <div class="flex flex-1 flex-col overflow-hidden">
        <div class="flex-1 overflow-auto">
          <div class="@container/main flex flex-1 flex-col gap-2">
            <div class="flex flex-col gap-4 py-4 md:gap-6 md:py-6">
              <!-- Generate view -->
              <div v-if="currentView === 'generate'" class="px-4 lg:px-6">
                <ResultPanel />
              </div>

              <!-- History view -->
              <div v-else-if="currentView === 'history'" class="px-4 lg:px-6">
                <HistoryList />
              </div>

              <!-- Settings view -->
              <div v-else-if="currentView === 'settings'" class="px-4 lg:px-6">
                <SettingsPanel />
              </div>

              <!-- Downloads view -->
              <div v-else-if="currentView === 'downloads'" class="px-4 lg:px-6">
                <DownloadsPage />
              </div>
            </div>
          </div>
        </div>
      </div>
    </SidebarInset>
  </SidebarProvider>
</template>
