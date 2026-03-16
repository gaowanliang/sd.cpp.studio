<script setup lang="ts">
import type { Component } from "vue"

import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from '@/components/ui/sidebar'

interface NavItem {
  title: string
  url?: string
  icon?: Component
  action?: () => void
}

defineProps<{
  items: NavItem[]
}>()
</script>

<template>
  <SidebarGroup>
    <SidebarGroupContent>
      <SidebarMenu>
        <SidebarMenuItem
          v-for="item in items"
          :key="item.title"
        >
          <SidebarMenuButton
            :as-child="!!item.url"
            class="cursor-pointer"
            @click="item.action?.()"
          >
            <a v-if="item.url" :href="item.url" target="_blank" rel="noopener noreferrer">
              <component :is="item.icon" v-if="item.icon" />
              {{ item.title }}
            </a>
            <template v-else>
              <component :is="item.icon" v-if="item.icon" />
              {{ item.title }}
            </template>
          </SidebarMenuButton>
        </SidebarMenuItem>
      </SidebarMenu>
    </SidebarGroupContent>
  </SidebarGroup>
</template>
