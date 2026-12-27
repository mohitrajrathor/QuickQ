<script setup>
import { watch } from 'vue'
import { useRoute } from 'vue-router'
import Drawer from 'primevue/drawer'
import SidebarNav from '@/components/layout/SidebarNav.vue'
import AppTopbar from '@/components/layout/AppTopbar.vue'
import ShortcutsDialog from '@/components/layout/ShortcutsDialog.vue'
import { useUiStore } from '@/stores/ui'
import { useHotkey } from '@/composables/useHotkey'

const ui = useUiStore()
const route = useRoute()

useHotkey('?', () => ui.setShortcuts(true))
watch(() => route.fullPath, () => ui.setMobileNav(false))
</script>

<template>
  <div class="min-h-screen bg-app">
    <aside class="fixed inset-y-0 left-0 z-40 hidden w-60 border-r border-line bg-surface lg:block">
      <SidebarNav />
    </aside>
    <Drawer :visible="ui.mobileNavOpen" class="!w-64" :show-close-icon="false" @update:visible="ui.setMobileNav" aria-label="Navigation">
      <template #container>
        <SidebarNav @navigate="ui.setMobileNav(false)" />
      </template>
    </Drawer>
    <div class="lg:pl-60">
      <AppTopbar />
      <main id="main" class="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <router-view v-slot="{ Component }">
          <component :is="Component" />
        </router-view>
      </main>
    </div>
    <ShortcutsDialog />
  </div>
</template>
