<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import Menu from 'primevue/menu'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { useTheme } from '@/composables/useTheme'

const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()
const { preference, setTheme } = useTheme()
const menu = ref(null)

const items = computed(() => [
  { label: auth.user?.email || 'Signed in', items: [] },
  {
    label: 'Theme',
    items: [
      { label: 'Light', icon: preference.value === 'light' ? 'pi pi-check' : 'pi pi-sun', command: () => setTheme('light') },
      { label: 'Dark', icon: preference.value === 'dark' ? 'pi pi-check' : 'pi pi-moon', command: () => setTheme('dark') },
      { label: 'System', icon: preference.value === 'system' ? 'pi pi-check' : 'pi pi-desktop', command: () => setTheme('system') },
    ],
  },
  { separator: true },
  { label: 'Keyboard shortcuts', icon: 'pi pi-question-circle', command: () => ui.setShortcuts(true) },
  {
    label: 'Sign out',
    icon: 'pi pi-sign-out',
    command: () => {
      auth.logout()
      router.push({ name: 'login' })
    },
  },
])
</script>

<template>
  <button
    type="button"
    class="flex items-center gap-2 rounded-md p-1 pr-2 text-sm text-fg-2 transition-colors hover:bg-subtle"
    aria-haspopup="menu"
    aria-controls="user-menu"
    :aria-label="`Account menu for ${auth.user?.email || 'user'}`"
    @click="menu.toggle($event)"
  >
    <span class="flex h-7 w-7 items-center justify-center rounded-full bg-indigo-600 text-[11px] font-semibold text-white">{{ auth.initials }}</span>
    <span class="hidden max-w-[160px] truncate md:inline">{{ auth.user?.email }}</span>
    <i class="pi pi-chevron-down text-[10px] text-muted" aria-hidden="true" />
  </button>
  <Menu id="user-menu" ref="menu" :model="items" popup />
</template>
