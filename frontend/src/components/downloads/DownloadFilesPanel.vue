<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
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
  Table,
  TableBody,
  TableCell,
  TableEmpty,
  TableHead,
  TableHeader,
  TableRow
} from "@/components/ui/table";
import {
  deleteLocalDownloadFile,
  fetchDownloadTargets,
  fetchLocalDownloadFiles,
} from "@/composables/useApi";
import { toast } from "vue-sonner";

type DownloadTarget = {
  id: string;
  label: string;
  path: string;
};

type LocalFile = {
  name: string;
  relative_path: string;
  full_path: string;
  size: number;
  modified_at: string;
};

const targets = ref<DownloadTarget[]>([]);
const selectedTarget = ref("");
const files = ref<LocalFile[]>([]);
const isLoading = ref(false);
const isLoadingTargets = ref(false);

function formatBytes(value: number) {
  if (!Number.isFinite(value) || value <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let idx = 0;
  let val = value;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val.toFixed(val >= 10 || idx === 0 ? 0 : 1)} ${units[idx]}`;
}

function formatTime(value: string) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

async function loadTargets() {
  isLoadingTargets.value = true;
  try {
    const data = await fetchDownloadTargets();
    targets.value = data.targets ?? [];
    if (!selectedTarget.value) {
      selectedTarget.value = data.default_id || targets.value[0]?.id || "";
    }
  } catch (error) {
    toast.error("Failed to load target folders", {
      description: error instanceof Error ? error.message : String(error),
    });
  } finally {
    isLoadingTargets.value = false;
  }
}

async function loadFiles() {
  if (!selectedTarget.value) return;
  isLoading.value = true;
  try {
    const data = await fetchLocalDownloadFiles(selectedTarget.value);
    files.value = data.items ?? [];
  } catch (error) {
    toast.error("Failed to load local files", {
      description: error instanceof Error ? error.message : String(error),
    });
  } finally {
    isLoading.value = false;
  }
}

async function deleteFile(file: LocalFile) {
  const confirmed = window.confirm(`Delete file?\n${file.relative_path}`);
  if (!confirmed) return;
  try {
    await deleteLocalDownloadFile(selectedTarget.value, file.relative_path);
    await loadFiles();
    toast("File deleted", { description: file.relative_path });
  } catch (error) {
    toast.error("Delete failed", {
      description: error instanceof Error ? error.message : String(error),
    });
  }
}

onMounted(async () => {
  await loadTargets();
  await loadFiles();
});

watch(
  () => selectedTarget.value,
  async () => {
    await loadFiles();
  }
);
</script>

<template>
  <Card>
    <CardHeader class="space-y-2">
      <div class="flex items-center justify-between gap-2">
        <CardTitle class="text-base">Local Files</CardTitle>
        <Button variant="ghost" size="sm" class="h-7 text-xs" :disabled="isLoading" @click="loadFiles">
          Refresh
        </Button>
      </div>
      <CardDescription>
        View and delete downloaded models from each target directory.
      </CardDescription>
    </CardHeader>
    <CardContent class="grid gap-3">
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

      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Name</TableHead>
            <TableHead>Relative Path</TableHead>
            <TableHead>Size</TableHead>
            <TableHead>Modified</TableHead>
            <TableHead>Action</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableEmpty v-if="!files.length" :colspan="5">
            No files found for this target.
          </TableEmpty>
          <TableRow v-for="file in files" :key="file.full_path">
            <TableCell class="max-w-[160px] truncate">
              {{ file.name }}
            </TableCell>
            <TableCell class="max-w-[220px] truncate">
              {{ file.relative_path }}
            </TableCell>
            <TableCell>{{ formatBytes(file.size) }}</TableCell>
            <TableCell>
              <Badge variant="secondary" class="text-[10px]">
                {{ formatTime(file.modified_at) }}
              </Badge>
            </TableCell>
            <TableCell>
              <Button
                variant="destructive"
                size="sm"
                class="h-7 text-xs"
                @click="deleteFile(file)"
              >
                Delete
              </Button>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </CardContent>
  </Card>
</template>
