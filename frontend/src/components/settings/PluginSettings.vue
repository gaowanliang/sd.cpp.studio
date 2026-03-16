<script setup lang="ts">
import { ref, watch } from "vue";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { IconEye, IconEyeOff } from "@tabler/icons-vue";
import { usePluginStore } from "@/stores/plugins";

const pluginStore = usePluginStore();

const editConfigs = ref<Record<string, Record<string, unknown>>>({});
const showPasswords = ref<Record<string, boolean>>({});

watch(
  () => pluginStore.plugins,
  (plugins) => {
    for (const p of plugins) {
      if (!editConfigs.value[p.name]) {
        editConfigs.value[p.name] = { ...p.config };
      }
    }
  },
  { immediate: true, deep: true }
);

function updateField(pluginName: string, fieldName: string, value: unknown) {
  if (!editConfigs.value[pluginName]) editConfigs.value[pluginName] = {};
  editConfigs.value[pluginName][fieldName] = value;
}

function togglePasswordVisibility(key: string) {
  showPasswords.value[key] = !showPasswords.value[key];
}

function isMultilineString(field: { type: string; default?: unknown }) {
  if (field.type !== "string") return false;
  const def = String(field.default ?? "");
  return def.includes("\n") || def.startsWith("{") || def.startsWith("[");
}

async function save(pluginName: string) {
  const cfg = editConfigs.value[pluginName];
  if (cfg) {
    await pluginStore.saveConfig(pluginName, cfg);
  }
}
</script>

<template>
  <div v-for="plugin in pluginStore.plugins" :key="plugin.name" class="mt-4">
    <Card>
      <CardHeader>
        <div class="flex items-center gap-2">
          <CardTitle class="text-base">{{ plugin.display_name }}</CardTitle>
          <Badge
            v-if="editConfigs[plugin.name]?.enabled"
            variant="default"
            class="text-[10px]"
          >
            Active
          </Badge>
        </div>
        <CardDescription v-if="plugin.description">
          {{ plugin.description }}
        </CardDescription>
      </CardHeader>
      <CardContent class="grid gap-2">
        <div
          v-for="field in plugin.config_schema"
          :key="field.name"
          :class="[
            'rounded-md border px-3 py-2',
            isMultilineString(field)
              ? 'flex flex-col gap-2'
              : 'flex items-center justify-between'
          ]"
        >
          <div class="flex flex-col gap-0.5">
            <Label class="text-xs">{{ field.label }}</Label>
            <span
              v-if="field.description"
              class="text-[10px] text-muted-foreground"
            >
              {{ field.description }}
            </span>
          </div>

          <!-- boolean → Switch -->
          <Switch
            v-if="field.type === 'boolean'"
            :model-value="!!(editConfigs[plugin.name]?.[field.name] ?? field.default)"
            @update:model-value="updateField(plugin.name, field.name, $event)"
          />

          <!-- password → Input with toggle -->
          <div
            v-else-if="field.type === 'password'"
            class="flex items-center gap-1 max-w-[220px]"
          >
            <Input
              :type="showPasswords[`${plugin.name}.${field.name}`] ? 'text' : 'password'"
              :model-value="String(editConfigs[plugin.name]?.[field.name] ?? '')"
              @update:model-value="updateField(plugin.name, field.name, $event)"
              class="h-7 text-xs"
            />
            <Button
              variant="ghost"
              size="icon"
              class="size-7 shrink-0"
              @click="togglePasswordVisibility(`${plugin.name}.${field.name}`)"
            >
              <IconEye
                v-if="!showPasswords[`${plugin.name}.${field.name}`]"
                class="size-3.5"
              />
              <IconEyeOff v-else class="size-3.5" />
            </Button>
          </div>

          <!-- number → Input type=number -->
          <Input
            v-else-if="field.type === 'number'"
            type="number"
            :model-value="editConfigs[plugin.name]?.[field.name] ?? field.default"
            @update:model-value="updateField(plugin.name, field.name, Number($event))"
            class="h-7 text-xs max-w-[120px]"
          />

          <!-- multiline string → Textarea -->
          <Textarea
            v-else-if="isMultilineString(field)"
            :model-value="String(editConfigs[plugin.name]?.[field.name] ?? '')"
            @update:model-value="updateField(plugin.name, field.name, $event)"
            class="text-xs font-mono min-h-[100px]"
          />

          <!-- string → Input -->
          <Input
            v-else
            :model-value="String(editConfigs[plugin.name]?.[field.name] ?? '')"
            @update:model-value="updateField(plugin.name, field.name, $event)"
            class="h-7 text-xs max-w-[220px]"
          />
        </div>

        <div class="flex justify-end pt-2">
          <Button size="sm" class="h-8 text-xs" @click="save(plugin.name)">
            Save
          </Button>
        </div>
      </CardContent>
    </Card>
  </div>

  <div
    v-if="pluginStore.plugins.length === 0 && !pluginStore.loading"
    class="text-sm text-muted-foreground py-4 text-center"
  >
    No plugins found
  </div>
</template>
