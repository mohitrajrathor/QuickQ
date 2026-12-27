<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import AppLogo from '@/components/ui/AppLogo.vue'
import { useAuthStore } from '@/stores/auth'
import { API_DOCS_URL, GITHUB_URL } from '@/services/config'

const emit = defineEmits(['navigate'])
const route = useRoute()
const auth = useAuthStore()

const items = computed(() => [
  { label: 'Chatbots', icon: 'pi pi-comments', to: '/dashboard', active: route.path.startsWith('/dashboard') },
  ...(auth.isAdmin ? [{ label: 'Admin', icon: 'pi pi-shield', to: '/admin', active: route.path.startsWith('/admin') }] : []),
])
const resources = [
  { label: 'API reference', icon: 'pi pi-book', href: API_DOCS_URL },
  { label: 'GitHub', icon: 'pi pi-github', href: GITHUB_URL },
]
</script>

<template>
  <div class="flex h-full flex-col">
    <div class="flex h-14 items-center px-4">
      <AppLogo to="/dashboard" />
    </div>
    <nav class="flex-1 space-y-6 px-3 py-2" aria-label="Primary">
      <ul class="space-y-0.5">
        <li v-for="item in items" :key="item.to">
          <router-link
            :to="item.to"
            class="flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm font-medium transition-colors"
            :class="item.active ? 'bg-subtle text-fg' : 'text-muted hover:bg-subtle hover:text-fg'"
            :aria-current="item.active ? 'page' : undefined"
            @click="emit('navigate')"
          >
            <i :class="item.icon" class="text-sm" aria-hidden="true" /> {{ item.label }}
          </router-link>
        </li>
      </ul>
      <div>
        <p class="mb-1 px-2.5 text-[11px] font-semibold uppercase tracking-wide text-muted">Resources</p>
        <ul class="space-y-0.5">
          <li v-for="r in resources" :key="r.label">
            <a :href="r.href" target="_blank" rel="noopener" class="flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm text-muted transition-colors hover:bg-subtle hover:text-fg">
              <i :class="r.icon" class="text-sm" aria-hidden="true" /> {{ r.label }}
              <i class="pi pi-external-link ml-auto text-[10px]" aria-hidden="true" />
              <span class="sr-only">(opens in a new tab)</span>
            </a>
          </li>
        </ul>
      </div>
    </nav>
    <div class="border-t border-line p-3 text-xs text-muted">
      Press <kbd class="qq-kbd">?</kbd> for keyboard shortcuts
    </div>
  </div>
</template>
