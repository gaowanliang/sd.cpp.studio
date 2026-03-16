<script setup lang="ts">
import { ScrollArea } from '@/components/ui/scroll-area'
import { Separator } from '@/components/ui/separator'
import PromptInput from './PromptInput.vue'
import ModelSelect from './ModelSelect.vue'
import BasicParams from './BasicParams.vue'
import AdvancedParams from './AdvancedParams.vue'
import InitImageUpload from './InitImageUpload.vue'
</script>

<template>
  <ScrollArea class="h-full">
    <div class="grid gap-4 pr-3">
      <PromptInput />
      <Separator />
      <ModelSelect />
      <Separator />
      <BasicParams />
      <Separator />
      <InitImageUpload />
      <Separator />
      <AdvancedParams />
    </div>
  </ScrollArea>
</template>
