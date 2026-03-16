<script setup lang="ts">
import { computed, ref } from "vue";
import { Button } from "@/components/ui/button";
import ZImageDownloadPanel from "@/components/generate/ZImageDownloadPanel.vue";
import DirectDownloadPanel from "@/components/downloads/DirectDownloadPanel.vue";
import DownloadTasksPanel from "@/components/downloads/DownloadTasksPanel.vue";
import DownloadFilesPanel from "@/components/downloads/DownloadFilesPanel.vue";
import DownloadSettingsPanel from "@/components/downloads/DownloadSettingsPanel.vue";

const sections = [
  { key: "zimage", label: "Z-Image", component: ZImageDownloadPanel },
  { key: "direct", label: "Direct URL", component: DirectDownloadPanel },
  { key: "tasks", label: "Tasks", component: DownloadTasksPanel },
  { key: "files", label: "Local Files", component: DownloadFilesPanel },
  { key: "settings", label: "Settings", component: DownloadSettingsPanel },
];

const current = ref(sections[0].key);
const currentSection = computed(() => sections.find((s) => s.key === current.value));
</script>

<template>
  <div class="grid gap-4 lg:grid-cols-[220px_minmax(0,1fr)]">
    <div class="lg:pt-2">
      <div class="overflow-x-auto lg:overflow-visible">
        <div class="flex min-w-max items-center gap-2 lg:flex-col lg:items-stretch">
          <Button
            v-for="section in sections"
            :key="section.key"
            size="sm"
            class="h-8 text-xs lg:justify-start"
            :variant="current === section.key ? 'secondary' : 'ghost'"
            @click="current = section.key"
          >
            {{ section.label }}
          </Button>
        </div>
      </div>
    </div>

    <component :is="currentSection?.component" />
  </div>
</template>
