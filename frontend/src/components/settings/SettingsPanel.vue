<script setup lang="ts">
import { computed, ref } from "vue";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import {
  PERSISTABLE_FIELDS,
  type PersistedKey,
  useGenerationStore
} from "@/stores/generation";
import PluginSettings from "./PluginSettings.vue";

const gen = useGenerationStore();
const currentSection = ref<"autosave" | "plugins">("autosave");

const groupedFields = computed(() => {
  const groups: Record<string, typeof PERSISTABLE_FIELDS> = {};
  for (const field of PERSISTABLE_FIELDS) {
    if (!groups[field.group]) groups[field.group] = [];
    groups[field.group].push(field);
  }
  return Object.entries(groups).map(([group, fields]) => ({
    group,
    fields,
  }));
});

const totalCount = computed(() => PERSISTABLE_FIELDS.length);
const selectedCount = computed(() => gen.persistedKeys.length);

function isChecked(key: PersistedKey) {
  return gen.isPersistedKey(key);
}

function toggleKey(key: PersistedKey, checked: boolean) {
  gen.togglePersistedKey(key, checked);
}

function selectAll() {
  gen.setPersistedKeys(PERSISTABLE_FIELDS.map(field => field.key));
}

function clearAll() {
  gen.setPersistedKeys([]);
}

function resetDefaults() {
  gen.resetPersistedKeys();
}
</script>

<template>
  <div class="grid gap-4 lg:grid-cols-[220px_minmax(0,1fr)]">
    <div class="lg:pt-2">
      <div class="overflow-x-auto lg:overflow-visible">
        <div class="flex min-w-max items-center gap-2 lg:flex-col lg:items-stretch">
          <Button
            :variant="currentSection === 'autosave' ? 'secondary' : 'ghost'"
            size="sm"
            class="h-8 text-xs lg:justify-start"
            @click="currentSection = 'autosave'"
          >
            Auto-Save
          </Button>
          <Button
            :variant="currentSection === 'plugins' ? 'secondary' : 'ghost'"
            size="sm"
            class="h-8 text-xs lg:justify-start"
            @click="currentSection = 'plugins'"
          >
            Plugins
          </Button>
        </div>
      </div>
    </div>

    <Card v-if="currentSection === 'autosave'">
      <CardHeader>
        <CardTitle>Auto-Save Settings</CardTitle>
        <CardDescription>
          Choose which parameters are saved locally and restored when you open the app.
        </CardDescription>
      </CardHeader>
      <CardContent class="grid gap-4">
        <div class="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <p class="text-xs text-muted-foreground">
            Saved fields: {{ selectedCount }} / {{ totalCount }}
          </p>
          <div class="flex flex-wrap items-center gap-2">
            <Button variant="secondary" size="sm" class="h-8 text-xs" @click="selectAll">
              Select All
            </Button>
            <Button variant="outline" size="sm" class="h-8 text-xs" @click="clearAll">
              Clear
            </Button>
            <Button variant="ghost" size="sm" class="h-8 text-xs" @click="resetDefaults">
              Reset Defaults
            </Button>
          </div>
        </div>

        <div v-for="group in groupedFields" :key="group.group" class="grid gap-2">
          <div class="text-sm font-medium">{{ group.group }}</div>
          <div class="grid gap-2">
            <div
              v-for="field in group.fields"
              :key="field.key"
              class="flex items-center justify-between rounded-md border px-3 py-2"
            >
              <Label class="text-xs text-muted-foreground">{{ field.label }}</Label>
              <Checkbox
                :model-value="isChecked(field.key)"
                @update:modelValue="(val) => toggleKey(field.key, !!val)"
              />
            </div>
          </div>
        </div>
      </CardContent>
    </Card>

    <div v-else-if="currentSection === 'plugins'">
      <PluginSettings />
    </div>
  </div>
</template>
