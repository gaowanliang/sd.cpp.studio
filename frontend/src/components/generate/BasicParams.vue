<script setup lang="ts">
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger
} from "@/components/ui/tooltip";
import SliderWithInput from "@/components/shared/SliderWithInput.vue";
import { useGenerationStore } from "@/stores/generation";
import { IconDice } from "@tabler/icons-vue";
import { onMounted, watch } from "vue";

const gen = useGenerationStore();

const samplers = [
  "euler",
  "euler_a",
  "heun",
  "dpm2",
  "dpm++2s_a",
  "dpm++2m",
  "dpm++2mv2",
  "ipndm",
  "ipndm_v",
  "lcm"
];

const schedulers = [
  "default",
  "discrete",
  "karras",
  "exponential",
  "ays",
  "gits"
];

function ensureSamplerSchedulerDefaults() {
  if (!samplers.includes(gen.sampler)) {
    gen.sampler = samplers[0];
  }
  if (!schedulers.includes(gen.scheduler)) {
    gen.scheduler = schedulers[0];
  }
}

function randomSeed() {
  gen.seed = Math.floor(Math.random() * 2147483647);
}

onMounted(ensureSamplerSchedulerDefaults);
watch(
  () => [gen.sampler, gen.scheduler],
  () => ensureSamplerSchedulerDefaults(),
  { immediate: true }
);
</script>

<template>
  <div class="grid gap-3">
    <!-- Sampler & Scheduler -->
    <div class="grid grid-cols-2 gap-2">
      <div class="grid gap-1.5">
        <Label class="text-xs text-muted-foreground">Sampler</Label>
        <Select v-model="gen.sampler">
          <SelectTrigger class="w-full text-xs">
            <SelectValue placeholder="Select sampler">
              {{ gen.sampler }}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem
              v-for="s in samplers"
              :key="s"
              :value="s"
              class="text-xs"
            >
              {{ s }}
            </SelectItem>
          </SelectContent>
        </Select>
      </div>
      <div class="grid gap-1.5">
        <Label class="text-xs text-muted-foreground">Scheduler</Label>
        <Select v-model="gen.scheduler">
          <SelectTrigger class="w-full text-xs">
            <SelectValue placeholder="Select scheduler">
              {{ gen.scheduler }}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem
              v-for="s in schedulers"
              :key="s"
              :value="s"
              class="text-xs"
            >
              {{ s }}
            </SelectItem>
          </SelectContent>
        </Select>
      </div>
    </div>

    <!-- Steps -->
    <SliderWithInput
      label="Steps"
      :min="1"
      :max="100"
      :step="1"
      v-model="gen.steps"
    />

    <!-- CFG Scale -->
    <SliderWithInput
      label="CFG Scale"
      :min="1"
      :max="30"
      :step="0.5"
      v-model="gen.cfgScale"
    />

    <!-- Guidance -->
    <SliderWithInput
      label="Guidance"
      :min="0"
      :max="20"
      :step="0.1"
      v-model="gen.guidance"
    />

    <!-- Width & Height -->
    <div class="grid grid-cols-2 gap-2">
      <SliderWithInput
        label="Width"
        :min="256"
        :max="2048"
        :step="64"
        v-model="gen.width"
      />
      <SliderWithInput
        label="Height"
        :min="256"
        :max="2048"
        :step="64"
        v-model="gen.height"
      />
    </div>

    <!-- Seed -->
    <div class="grid gap-2">
      <div class="flex items-center justify-between">
        <Label class="text-xs text-muted-foreground">Seed</Label>
        <div class="flex items-center gap-1">
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger as-child>
                <Button
                  variant="ghost"
                  size="icon"
                  class="size-6"
                  @click="randomSeed"
                >
                  <IconDice class="size-3.5" />
                </Button>
              </TooltipTrigger>
              <TooltipContent>
                <p>Random seed</p>
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
          <Button
            variant="ghost"
            size="sm"
            class="h-6 text-xs px-2"
            @click="gen.seed = -1"
          >
            -1
          </Button>
        </div>
      </div>
      <input
        type="number"
        v-model.number="gen.seed"
        class="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-xs transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
      />
      <p class="text-xs text-muted-foreground">-1 for random seed</p>
    </div>
  </div>
</template>
