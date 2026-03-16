<script setup lang="ts">
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger
} from "@/components/ui/collapsible";
import { useGenerationStore } from "@/stores/generation";
import { ref } from "vue";
import {
  IconPlayerPlay,
  IconPlayerStop,
  IconChevronDown
} from "@tabler/icons-vue";

const gen = useGenerationStore();
const showNegative = ref(false);
</script>

<template>
  <div class="grid gap-3">
    <div class="grid gap-1.5">
      <Label for="prompt" class="text-xs text-muted-foreground">Prompt</Label>
      <Textarea
        id="prompt"
        v-model="gen.prompt"
        placeholder="Describe the image you want to generate..."
        class="min-h-[100px] resize-y text-sm"
      />
    </div>

    <Collapsible v-model:open="showNegative">
      <CollapsibleTrigger
        class="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground cursor-pointer transition-colors"
      >
        <IconChevronDown
          class="size-3.5 transition-transform"
          :class="{ 'rotate-180': showNegative }"
        />
        Negative prompt
      </CollapsibleTrigger>
      <CollapsibleContent>
        <Textarea
          v-model="gen.negativePrompt"
          placeholder="What to avoid in the generated image..."
          class="mt-2 min-h-[60px] resize-y text-sm"
        />
      </CollapsibleContent>
    </Collapsible>

    <Button
      v-if="!gen.isGenerating"
      class="w-full"
      :disabled="!gen.canGenerate"
      @click="gen.generate()"
    >
      <IconPlayerPlay class="size-4 mr-1" />
      Generate
    </Button>
    <Button
      v-else
      variant="destructive"
      class="w-full"
      @click="gen.cancelGeneration()"
    >
      <IconPlayerStop class="size-4 mr-1" />
      Cancel
    </Button>
  </div>
</template>
