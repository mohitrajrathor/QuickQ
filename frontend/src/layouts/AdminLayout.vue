<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import ConfirmDialog from 'primevue/confirmdialog'
import { useAuthStore } from '@/stores/auth'
import AdminNav from '@/components/admin/AdminNav.vue'
import AppLogo from '@/components/ui/AppLogo.vue'
import ThemeToggle from '@/components/ui/ThemeToggle.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const pageTitle = computed(() => route.meta?.crumb || 'Overview')
const email = computed(() => auth.user?.email || '')
const initial = computed(() => (email.value[0] || 'A').toUpperCase())

function signOut() {
  auth.logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <div class="min-h-screen bg-app text-fg">
    <ConfirmDialog group="admin" class="w-[min(28rem,calc(100vw-2rem))]" />

    <aside class="fixed inset-y-0 left-0 z-20 hidden w-60 flex-col border-r border-line bg-surface lg:flex">
      <div class="flex h-14 items-center gap-2 border-b border-line px-5">
        <AppLogo to="/admin" />
        <span class="rounded bg-subtle px-1.5 py-0.5 text-[0.7rem] font-medium text-fg-2">Admin</span>
      </div>
      <div class="flex-1 overflow-y-auto px-3 py-4">
        <AdminNav />
      </div>
      <div class="space-y-1 border-t border-line p-3">
        <RouterLink
          to="/dashboard"
          class="flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm text-fg-2 hover:bg-subtle hover:text-fg focus-visible:outline-2 focus-visible:outline-indigo-500"
        >
          <i class="pi pi-arrow-left text-sm" aria-hidden="true" />Back to app
        </RouterLink>
        <div class="flex items-center gap-2.5 px-2.5 py-1.5">
          <span class="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-xs font-semibold text-accent-fg" aria-hidden="true">{{ initial }}</span>
          <span class="min-w-0 flex-1 truncate text-xs text-fg-2" :title="email">{{ email }}</span>
          <Button icon="pi pi-sign-out" text rounded size="small" severity="secondary" aria-label="Sign out" @click="signOut" />
        </div>
      </div>
    </aside>

    <div class="lg:pl-60">
      <header class="sticky top-0 z-10 border-b border-line bg-surface/95 backdrop-blur">
        <div class="flex h-14 items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <nav aria-label="Breadcrumb" class="flex items-center gap-2 text-sm">
            <AppLogo to="/admin" compact class="lg:hidden" />
            <span class="text-muted">Admin</span>
            <i class="pi pi-angle-right text-xs text-muted" aria-hidden="true" />
            <span class="font-medium text-fg" aria-current="page">{{ pageTitle }}</span>
          </nav>
          <div class="flex items-center gap-2">
            <ThemeToggle />
            <RouterLink to="/dashboard" class="text-sm text-fg-2 hover:text-fg lg:hidden">Back to app</RouterLink>
          </div>
        </div>
        <div class="border-t border-line lg:hidden">
          <AdminNav orientation="horizontal" />
        </div>
      </header>

      <main id="main" tabindex="-1" class="mx-auto max-w-7xl px-4 py-6 focus:outline-none sm:px-6 lg:px-8 lg:py-8">
        <RouterView v-slot="{ Component }">
          <component :is="Component" :key="route.name" />
        </RouterView>
      </main>
    </div>
  </div>
</template>
