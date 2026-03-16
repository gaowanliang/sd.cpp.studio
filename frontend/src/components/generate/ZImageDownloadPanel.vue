<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle
} from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  fetchDownloadFiles,
  fetchDownloadSettings,
  fetchDownloadSources,
  fetchDownloadStatus,
  startDownload,
} from "@/composables/useApi";
import { useModelsStore } from "@/stores/models";
import { toast } from "vue-sonner";

type DownloadSource = {
  id: string;
  label: string;
  repo: string;
  target_dir: string;
  recommended: string[];
};

type DownloadFile = {
  name: string;
  display_name?: string;
  recommended: boolean;
};

const modelsStore = useModelsStore();

const sources = ref<DownloadSource[]>([]);
const files = ref<DownloadFile[]>([]);
const selectedSource = ref("");
const selectedFile = ref("");
const isLoadingSources = ref(false);
const isLoadingFiles = ref(false);
const isDownloading = ref(false);
const progress = ref(0);
const statusText = ref("");
const hasAria2 = ref(false);
const method = ref("auto");
let active = true;

const canDownload = computed(() =>
  !!selectedSource.value && !!selectedFile.value && !isDownloading.value
);

const selectedLabel = computed(() => {
  const match = files.value.find((file) => file.name === selectedFile.value);
  return match?.display_name || match?.name || "Select a file";
});

function pickDefaultFile(fileList: DownloadFile[]) {
  const recommended = fileList.find((file) => file.recommended);
  return recommended?.name ?? fileList[0]?.name ?? "";
}

async function loadSources() {
  isLoadingSources.value = true;
  try {
    const data = await fetchDownloadSources();
    sources.value = data.sources ?? [];
    if (!selectedSource.value && sources.value.length > 0) {
      selectedSource.value = sources.value[0].id;
    }
    const settings = await fetchDownloadSettings().catch(() => null);
    if (settings) {
      hasAria2.value = !!settings.has_aria2;
    }
  } catch (error) {
    toast.error("Failed to load downloads", {
      description: error instanceof Error ? error.message : String(error),
    });
  } finally {
    isLoadingSources.value = false;
  }
}

async function loadFiles(sourceId: string) {
  if (!sourceId) return;
  isLoadingFiles.value = true;
  files.value = [];
  selectedFile.value = "";
  try {
    const data = await fetchDownloadFiles(sourceId);
    files.value = data.files ?? [];
    selectedFile.value = pickDefaultFile(files.value);
  } catch (error) {
    toast.error("Failed to load file list", {
      description: error instanceof Error ? error.message : String(error),
    });
  } finally {
    isLoadingFiles.value = false;
  }
}

async function pollStatus(taskId: string) {
  while (active) {
    try {
      const status = await fetchDownloadStatus(taskId);
      if (status.total > 0) {
        progress.value = Math.round((status.downloaded / status.total) * 100);
      }
      statusText.value = status.status;

      if (status.status === "completed") {
        isDownloading.value = false;
        toast("Download completed", {
          description: status.path,
        });
        modelsStore.fetchModels();
        return;
      }
      if (status.status === "cancelled") {
        isDownloading.value = false;
        toast("Download cancelled", {
          description: status.path,
        });
        return;
      }
      if (status.status === "error") {
        isDownloading.value = false;
        toast.error("Download failed", {
          description: status.error || "Unknown error",
        });
        return;
      }
    } catch (error) {
      isDownloading.value = false;
      toast.error("Download failed", {
        description: error instanceof Error ? error.message : String(error),
      });
      return;
    }

    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
}

async function startDownloadTask() {
  if (!canDownload.value) return;
  isDownloading.value = true;
  progress.value = 0;
  statusText.value = "starting";
  try {
    const result = await startDownload(selectedSource.value, selectedFile.value, { method: method.value });
    await pollStatus(result.task_id);
  } catch (error) {
    isDownloading.value = false;
    toast.error("Download failed", {
      description: error instanceof Error ? error.message : String(error),
    });
  }
}

onMounted(async () => {
  await loadSources();
});

watch(
  () => selectedSource.value,
  async (value) => {
    if (value) {
      await loadFiles(value);
    }
  }
);

onBeforeUnmount(() => {
  active = false;
});
</script>

<template>
  <Card>
    <CardHeader class="space-y-2">
      <div class="flex items-center justify-between gap-2">
        <CardTitle class="text-base">Z-Image Downloads</CardTitle>
        <Badge variant="secondary" class="text-[10px]">4GB VRAM Presets</Badge>
      </div>
      <CardDescription>
        Curated Z-Image bundles and compatible weights from Hugging Face.
      </CardDescription>
    </CardHeader>
    <CardContent class="grid gap-3">
      <div class="grid gap-1.5">
        <Label class="text-xs text-muted-foreground">Source</Label>
        <Select v-model="selectedSource" :disabled="isLoadingSources">
          <SelectTrigger class="w-full text-xs">
            <SelectValue placeholder="Select a source">
              {{ sources.find((source) => source.id === selectedSource)?.label || "Select a source" }}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem
              v-for="source in sources"
              :key="source.id"
              :value="source.id"
              class="text-xs"
            >
              {{ source.label }}
            </SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div class="grid gap-1.5">
        <Label class="text-xs text-muted-foreground">File</Label>
        <Select v-model="selectedFile" :disabled="isLoadingFiles || !selectedSource">
        <SelectTrigger class="w-full text-xs">
          <SelectValue placeholder="Select a file">
            {{ selectedLabel }}
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          <SelectItem
            v-for="file in files"
            :key="file.name"
            :value="file.name"
            class="text-xs"
          >
            <span class="flex w-full items-center justify-between gap-2">
              <span class="truncate">{{ file.display_name || file.name }}</span>
              <Badge v-if="file.recommended" variant="secondary" class="text-[10px]">
                Recommended
              </Badge>
            </span>
          </SelectItem>
        </SelectContent>
        </Select>
      </div>

      <div class="grid gap-1.5" v-if="hasAria2">
        <Label class="text-xs text-muted-foreground">Download Method</Label>
        <Select v-model="method">
          <SelectTrigger class="w-full text-xs">
            <SelectValue placeholder="Select method">
              {{ method }}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="auto" class="text-xs">auto</SelectItem>
            <SelectItem value="aria2" class="text-xs">aria2</SelectItem>
            <SelectItem value="builtin" class="text-xs">builtin</SelectItem>
          </SelectContent>
        </Select>
      </div>
      <div v-else class="text-[10px] text-muted-foreground">
        Configure aria2 in Settings to enable aria2 download.
      </div>

      <div class="flex flex-col gap-2">
        <Button
          variant="secondary"
          size="sm"
          class="h-8 text-xs"
          :disabled="!canDownload"
          @click="startDownloadTask"
        >
          {{ isDownloading ? `Downloading ${progress}%` : "Download Selected File" }}
        </Button>
        <p v-if="isDownloading" class="text-[10px] text-muted-foreground">
          {{ statusText }} - {{ progress }}%
        </p>
      </div>
    </CardContent>
  </Card>
</template>
