<script setup lang="ts">
import { Button } from "@/components/ui/button";
import HistoryEntry from "./HistoryEntry.vue";
import { useHistoryStore } from "@/stores/history";
import { IconTrash, IconHistory } from "@tabler/icons-vue";

const history = useHistoryStore();
</script>

<template>
  <div class="grid gap-4">
    <!-- Header -->
    <div class="flex items-center justify-between">
      <h2 class="text-lg font-medium">Generation History</h2>
      <Button
        v-if="history.entries.length > 0"
        variant="outline"
        size="sm"
        @click="history.clearAll()"
      >
        <IconTrash class="size-3.5 mr-1" />
        Clear All
      </Button>
    </div>

    <!-- List -->
    <div v-if="history.sortedEntries.length > 0" class="grid gap-2">
      <HistoryEntry
        v-for="entry in history.sortedEntries"
        :key="entry.id"
        :entry="entry"
      />
    </div>

    <!-- Empty state -->
    <div
      v-else
      class="flex flex-col items-center justify-center gap-3 py-16 text-muted-foreground"
    >
      <IconHistory class="size-12 opacity-30" />
      <p class="text-sm">No generation history yet</p>
      <p class="text-xs">History is stored in this session only</p>
    </div>
  </div>
</template>
