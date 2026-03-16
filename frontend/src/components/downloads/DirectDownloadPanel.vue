<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle
} from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  fetchDownloadSettings,
  fetchDownloadTargets,
  fetchDownloadStatus,
  startUrlDownload,
} from "@/composables/useApi";
import { useModelsStore } from "@/stores/models";
import { toast } from "vue-sonner";

type DownloadTarget = {
  id: string;
  label: string;
  path: string;
};

const modelsStore = useModelsStore();

const targets = ref<DownloadTarget[]>([]);
const selectedTarget = ref("");
const url = ref("");
const filename = ref("");
const hasAria2 = ref(false);
const method = ref("auto");
const isLoadingTargets = ref(false);
const isDownloading = ref(false);
const progress = ref(0);
const statusText = ref("");
let active = true;

const canDownload = computed(() => !!url.value.trim() && !isDownloading.value);

async function loadTargets() {
  isLoadingTargets.value = true;
  try {
    const data = await fetchDownloadTargets();
    targets.value = data.targets ?? [];
    if (!selectedTarget.value) {
      selectedTarget.value = data.default_id || targets.value[0]?.id || "";
    }
    const settings = await fetchDownloadSettings().catch(() => null);
    if (settings) {
      hasAria2.value = !!settings.has_aria2;
    }
  } catch (error) {
    toast.error("Failed to load download targets", {
      description: error instanceof Error ? error.message : String(error),
    });
  } finally {
    isLoadingTargets.value = false;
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
    const result = await startUrlDownload({
      url: url.value.trim(),
      target_dir: selectedTarget.value,
      filename: filename.value.trim() || undefined,
      method: method.value,
    });
    await pollStatus(result.task_id);
  } catch (error) {
    isDownloading.value = false;
    toast.error("Download failed", {
      description: error instanceof Error ? error.message : String(error),
    });
  }
}

onMounted(async () => {
  await loadTargets();
});

onBeforeUnmount(() => {
  active = false;
});
</script>

<template>
  <Card>
    <CardHeader class="space-y-2">
      <div class="flex items-center justify-between gap-2">
        <CardTitle class="text-base">Direct Download</CardTitle>
        <Badge variant="secondary" class="text-[10px]">Civitai / Hugging Face</Badge>
      </div>
      <CardDescription>
        Paste a model file URL and choose where it should be saved.
      </CardDescription>
    </CardHeader>
    <CardContent class="grid gap-3">
      <div class="grid gap-1.5">
        <Label class="text-xs text-muted-foreground">Download URL</Label>
        <Input
          v-model="url"
          type="url"
          placeholder="https://..."
          class="text-xs"
        />
      </div>

      <div class="grid gap-1.5">
        <Label class="text-xs text-muted-foreground">Target Folder</Label>
        <Select v-model="selectedTarget" :disabled="isLoadingTargets">
          <SelectTrigger class="w-full text-xs">
            <SelectValue placeholder="Select a folder">
              {{ targets.find((target) => target.id === selectedTarget)?.label || "Select a folder" }}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem
              v-for="target in targets"
              :key="target.id"
              :value="target.id"
              class="text-xs"
            >
              <span class="flex w-full items-center justify-between gap-2">
                <span>{{ target.label }}</span>
                <span class="text-[10px] text-muted-foreground">{{ target.path }}</span>
              </span>
            </SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div class="grid gap-1.5">
        <Label class="text-xs text-muted-foreground">Save As (optional)</Label>
        <Input
          v-model="filename"
          placeholder="Leave blank to use the remote filename"
          class="text-xs"
        />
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

      <p class="text-[10px] text-muted-foreground">
        Civitai / Hugging Face tokens are managed in Settings.
      </p>

      <div class="flex flex-col gap-2">
        <Button
          variant="secondary"
          size="sm"
          class="h-8 text-xs"
          :disabled="!canDownload"
          @click="startDownloadTask"
        >
          {{ isDownloading ? `Downloading ${progress}%` : "Download From URL" }}
        </Button>
        <p v-if="isDownloading" class="text-[10px] text-muted-foreground">
          {{ statusText }} - {{ progress }}%
        </p>
      </div>
    </CardContent>
  </Card>
</template>
