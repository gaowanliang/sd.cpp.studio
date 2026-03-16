<script setup lang="ts">
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue
} from "@/components/ui/select";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger
} from "@/components/ui/collapsible";
import SliderWithInput from "@/components/shared/SliderWithInput.vue";
import { useGenerationStore } from "@/stores/generation";
import { ref } from "vue";
import { IconChevronDown } from "@tabler/icons-vue";

const gen = useGenerationStore();
const isOpen = ref(false);
</script>

<template>
  <Collapsible v-model:open="isOpen">
    <CollapsibleTrigger
      class="flex w-full items-center justify-between py-2 text-sm font-medium hover:text-foreground cursor-pointer transition-colors"
    >
      Advanced Settings
      <IconChevronDown
        class="size-4 transition-transform"
        :class="{ 'rotate-180': isOpen }"
      />
    </CollapsibleTrigger>
    <CollapsibleContent>
      <div class="grid gap-3 pt-2">
        <!-- Strength (for img2img) -->
        <SliderWithInput
          label="Strength (img2img)"
          :min="0"
          :max="1"
          :step="0.01"
          v-model="gen.strength"
        />

        <!-- Batch Count -->
        <SliderWithInput
          label="Batch Count"
          :min="1"
          :max="8"
          :step="1"
          v-model="gen.batchCount"
        />

        <!-- CLIP Skip -->
        <SliderWithInput
          label="CLIP Skip"
          :min="-1"
          :max="12"
          :step="1"
          v-model="gen.clipSkip"
        />

        <!-- Preview Method -->
        <div class="grid gap-1.5">
          <Label class="text-xs text-muted-foreground">Preview Method</Label>
          <Select v-model="gen.previewMethod">
            <SelectTrigger class="w-full text-xs">
              <SelectValue placeholder="Select method">
                {{ gen.previewMethod === 'none' ? 'None' : (gen.previewMethod === 'taesd' ? 'TAESD' : gen.previewMethod) }}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none" class="text-xs">None</SelectItem>
              <SelectItem value="taesd" class="text-xs">TAESD</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <!-- Preview Interval -->
        <SliderWithInput
          v-if="gen.previewMethod !== 'none'"
          label="Preview Interval"
          :min="1"
          :max="10"
          :step="1"
          v-model="gen.previewInterval"
        />

        <!-- Toggles -->
        <div class="grid gap-2">
          <div class="flex items-center justify-between">
            <Label class="text-xs text-muted-foreground">VAE Tiling</Label>
            <Switch v-model:checked="gen.vaeTiling" />
          </div>
          <div class="flex items-center justify-between">
            <Label class="text-xs text-muted-foreground">Flash Attention</Label>
            <Switch v-model:checked="gen.flashAttn" />
          </div>
        </div>
      </div>
    </CollapsibleContent>
  </Collapsible>
</template>
