<script setup lang="ts">
import { Label } from '@/components/ui/label'
import { Slider } from '@/components/ui/slider'
import {
  NumberField,
  NumberFieldContent,
  NumberFieldDecrement,
  NumberFieldIncrement,
  NumberFieldInput,
} from '@/components/ui/number-field'

const props = defineProps<{
  label: string
  min: number
  max: number
  step?: number
  modelValue: number
}>()

const emit = defineEmits<{
  'update:modelValue': [value: number]
}>()

function onSliderUpdate(val: number[] | undefined) {
  if (val && val.length > 0) {
    emit('update:modelValue', val[0])
  }
}

function onNumberUpdate(val: number) {
  const clamped = Math.min(props.max, Math.max(props.min, val))
  emit('update:modelValue', clamped)
}
</script>

<template>
  <div class="grid gap-2">
    <div class="flex items-center justify-between">
      <Label class="text-xs text-muted-foreground">{{ label }}</Label>
      <NumberField
        :model-value="modelValue"
        :min="min"
        :max="max"
        :step="step ?? 1"
        @update:model-value="onNumberUpdate"
      >
        <NumberFieldContent>
          <NumberFieldDecrement />
          <NumberFieldInput class="w-16 h-7 text-xs" />
          <NumberFieldIncrement />
        </NumberFieldContent>
      </NumberField>
    </div>
    <Slider
      :model-value="[modelValue]"
      :min="min"
      :max="max"
      :step="step ?? 1"
      @update:model-value="onSliderUpdate"
    />
  </div>
</template>
