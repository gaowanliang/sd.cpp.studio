<script setup lang="ts">
import { ref, onMounted } from "vue";

import ParameterPanel from "@/components/generate/ParameterPanel.vue";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem
} from "@/components/ui/sidebar";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { fetchHealth } from "@/composables/useApi";
import ThemeColorPicker from "@/components/shared/ThemeColorPicker.vue";
import {
  IconBolt,
  IconBrandGithub,
  IconMoon,
  IconSun,
  IconPower
} from "@tabler/icons-vue";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
  DialogClose
} from "@/components/ui/dialog";

const isDark = ref(document.documentElement.classList.contains("dark"));

function toggleDark() {
  isDark.value = !isDark.value;
  document.documentElement.classList.toggle("dark", isDark.value);
}

const backendOnline = ref(false);
const isRestarting = ref(false);
const restartDialogOpen = ref(false);

async function restartBackend() {
  if (isRestarting.value || !backendOnline.value) return;
  isRestarting.value = true;
  try {
    await fetch("/api/restart", { method: "POST" });
  } catch {
    // ignore; backend may already be restarting
  } finally {
    backendOnline.value = false;
  }
  const maxAttempts = 30;
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    try {
      const data = await fetchHealth();
      if (data.status === "ok") {
        backendOnline.value = true;
        break;
      }
    } catch {
      // keep waiting
    }
  }
  isRestarting.value = false;
}

onMounted(async () => {
  try {
    const data = await fetchHealth();
    backendOnline.value = data.status === "ok";
  } catch {
    backendOnline.value = false;
  }
});
</script>

<template>
  <Sidebar variant="inset" side="right" collapsible="offcanvas">
    <SidebarHeader>
      <SidebarMenu>
        <SidebarMenuItem>
          <SidebarMenuButton
            as-child
            class="data-[slot=sidebar-menu-button]:!p-1.5"
          >
            <a href="#">
              <IconBolt class="!size-5" />
              <span class="text-base font-semibold">sd.cpp.studio</span>
            </a>
          </SidebarMenuButton>
        </SidebarMenuItem>
      </SidebarMenu>
    </SidebarHeader>
    <SidebarContent class="px-3 py-2">
      <ParameterPanel />
    </SidebarContent>
    <SidebarFooter>
      <Separator />
      <div class="flex items-center justify-between px-1 py-1">
        <div class="flex items-center gap-2 text-xs text-muted-foreground">
          <span
            class="size-2 rounded-full"
            :class="backendOnline ? 'bg-green-500' : 'bg-red-500'"
          />
          <span>{{ backendOnline ? "Connected" : "Offline" }}</span>
          <Button
            variant="ghost"
            size="icon-sm"
            class="size-5"
            :disabled="!backendOnline || isRestarting"
            @click="restartDialogOpen = true"
            aria-label="Restart sd.cpp"
            title="Restart sd.cpp"
          >
            <IconPower class="size-3" />
          </Button>
        </div>
        <div class="flex items-center gap-0.5">
          <ThemeColorPicker />
          <Button
            variant="ghost"
            size="icon"
            class="size-7"
            @click="toggleDark"
          >
            <IconSun v-if="isDark" class="size-3.5" />
            <IconMoon v-else class="size-3.5" />
          </Button>
          <Button variant="ghost" size="icon" class="size-7" as-child>
            <a
              href="https://github.com/gaowanliang/sd.cpp.studio"
              target="_blank"
              rel="noopener noreferrer"
            >
              <IconBrandGithub class="size-3.5" />
            </a>
          </Button>
        </div>
      </div>
    </SidebarFooter>

    <Dialog v-model:open="restartDialogOpen">
      <DialogContent class="max-w-sm">
        <DialogTitle>Restart sd.cpp?</DialogTitle>
        <DialogDescription>
          This will stop the backend and relaunch it. You may need to reload the model afterwards.
        </DialogDescription>
        <DialogFooter>
          <DialogClose as-child>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button
            variant="destructive"
            :disabled="isRestarting"
            @click="
              () => {
                restartDialogOpen = false;
                restartBackend();
              }
            "
          >
            Restart
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </Sidebar>
</template>
