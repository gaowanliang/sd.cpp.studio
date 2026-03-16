<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle
} from "@/components/ui/card";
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
  cancelDownloadTask,
  fetchDownloadTasks,
  pauseDownloadTask,
  resumeDownloadTask,
} from "@/composables/useApi";
import { toast } from "vue-sonner";

type DownloadTask = {
  id: string;
  status: string;
  downloaded: number;
  total: number;
  speed?: number;
  filename?: string;
  relative_path?: string;
  target_id?: string;
  method?: string;
  via?: string;
  error?: string;
  updated_at?: string;
};

const tasks = ref<DownloadTask[]>([]);
const isLoading = ref(false);
let timer: number | undefined;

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

function formatSpeed(value?: number) {
  if (!value || value <= 0) return "-";
  return `${formatBytes(value)}/s`;
}

function progressText(task: DownloadTask) {
  if (task.total > 0) {
    const pct = Math.min(100, Math.max(0, Math.round((task.downloaded / task.total) * 100)));
    return `${pct}% (${formatBytes(task.downloaded)} / ${formatBytes(task.total)})`;
  }
  return formatBytes(task.downloaded);
}

function statusClass(status: string) {
  const s = (status || "").toLowerCase();
  if (s === "downloading") return "bg-sky-500/10 text-sky-600 border-sky-500/30";
  if (s === "paused") return "bg-amber-500/10 text-amber-600 border-amber-500/30";
  if (s === "completed") return "bg-emerald-500/10 text-emerald-600 border-emerald-500/30";
  if (s === "error" || s === "cancelled") return "bg-rose-500/10 text-rose-600 border-rose-500/30";
  return "bg-muted text-muted-foreground border-border";
}

async function refreshTasks() {
  isLoading.value = true;
  try {
    const data = await fetchDownloadTasks({ include_finished: true, limit: 200 });
    tasks.value = data.tasks || [];
  } catch (error) {
    toast.error("Failed to load tasks", {
      description: error instanceof Error ? error.message : String(error),
    });
  } finally {
    isLoading.value = false;
  }
}

async function pauseTask(task: DownloadTask) {
  try {
    await pauseDownloadTask(task.id);
    await refreshTasks();
  } catch (error) {
    toast.error("Pause failed", {
      description: error instanceof Error ? error.message : String(error),
    });
  }
}

async function resumeTask(task: DownloadTask) {
  try {
    await resumeDownloadTask(task.id);
    await refreshTasks();
  } catch (error) {
    toast.error("Resume failed", {
      description: error instanceof Error ? error.message : String(error),
    });
  }
}

async function cancelTask(task: DownloadTask) {
  const confirmed = window.confirm("Cancel this download and remove temp file?");
  if (!confirmed) return;
  try {
    await cancelDownloadTask(task.id, true);
    await refreshTasks();
  } catch (error) {
    toast.error("Cancel failed", {
      description: error instanceof Error ? error.message : String(error),
    });
  }
}

onMounted(async () => {
  await refreshTasks();
  timer = window.setInterval(() => {
    refreshTasks();
  }, 2000);
});

onBeforeUnmount(() => {
  if (timer) {
    window.clearInterval(timer);
    timer = undefined;
  }
});
</script>

<template>
  <Card>
    <CardHeader class="space-y-2">
      <div class="flex items-center justify-between gap-2">
        <CardTitle class="text-base">Download Tasks</CardTitle>
        <Button variant="ghost" size="sm" class="h-7 text-xs" :disabled="isLoading" @click="refreshTasks">
          Refresh
        </Button>
      </div>
      <CardDescription>
        Monitor active and recent downloads. Pause, resume, or cancel as needed.
      </CardDescription>
    </CardHeader>
    <CardContent class="grid gap-3">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Status</TableHead>
            <TableHead>File</TableHead>
            <TableHead>Target</TableHead>
            <TableHead>Method</TableHead>
            <TableHead>Progress</TableHead>
            <TableHead>Speed</TableHead>
            <TableHead>Error</TableHead>
            <TableHead>Action</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableEmpty v-if="!tasks.length" :colspan="8">
            No download tasks yet.
          </TableEmpty>
          <TableRow v-for="task in tasks" :key="task.id">
            <TableCell>
              <Badge :class="statusClass(task.status)" variant="secondary">
                {{ task.status || "queued" }}
              </Badge>
            </TableCell>
            <TableCell class="max-w-[220px] truncate">
              {{ task.filename || task.relative_path || task.id }}
            </TableCell>
            <TableCell>
              {{ task.target_id || "-" }}
            </TableCell>
            <TableCell>
              {{ task.via ? `${task.via} / ${task.method || "-"}` : (task.method || "-") }}
            </TableCell>
            <TableCell>
              {{ progressText(task) }}
            </TableCell>
            <TableCell>
              {{ formatSpeed(task.speed) }}
            </TableCell>
            <TableCell class="max-w-[200px] truncate">
              {{ task.error || "-" }}
            </TableCell>
            <TableCell>
              <div class="flex flex-wrap gap-2">
                <Button
                  v-if="task.status === 'downloading'"
                  variant="outline"
                  size="sm"
                  class="h-7 text-xs"
                  @click="pauseTask(task)"
                >
                  Pause
                </Button>
                <Button
                  v-else-if="task.status === 'paused'"
                  variant="outline"
                  size="sm"
                  class="h-7 text-xs"
                  @click="resumeTask(task)"
                >
                  Resume
                </Button>
                <Button
                  v-if="!['completed','error','cancelled'].includes(task.status)"
                  variant="destructive"
                  size="sm"
                  class="h-7 text-xs"
                  @click="cancelTask(task)"
                >
                  Cancel
                </Button>
              </div>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </CardContent>
  </Card>
</template>
