<script setup>
import { ref } from 'vue'
import Button from 'primevue/button'
import AppLogo from '@/components/ui/AppLogo.vue'
import ThemeToggle from '@/components/ui/ThemeToggle.vue'
import { useAuthStore } from '@/stores/auth'
import { GITHUB_URL } from '@/services/config'

const auth = useAuthStore()
const open = ref(false)
const LINKS = [
  { href: '#demo', label: 'Demo' },
  { href: '#features', label: 'Features' },
  { href: '#how', label: 'How it works' },
  { href: '#metrics', label: 'Metrics' },
  { href: '#faq', label: 'FAQ' },
]
</script>

<template>
  <header class="sticky top-0 z-40 border-b border-line/70 bg-app/80 backdrop-blur">
    <nav class="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6" aria-label="Main">
      <AppLogo />
      <ul class="hidden items-center gap-1 md:flex">
        <li v-for="l in LINKS" :key="l.href">
          <a :href="l.href" class="rounded-md px-3 py-1.5 text-sm text-muted transition-colors hover:text-fg">{{ l.label }}</a>
        </li>
      </ul>
      <div class="flex items-center gap-1.5">
        <a :href="GITHUB_URL" target="_blank" rel="noopener" class="hidden h-8 w-8 items-center justify-center rounded-md text-muted hover:bg-subtle hover:text-fg sm:inline-flex" aria-label="QuickQ on GitHub">
          <i class="pi pi-github text-sm" aria-hidden="true" />
        </a>
        <ThemeToggle />
        <template v-if="auth.isAuthenticated">
          <Button as="router-link" to="/dashboard" label="Dashboard" size="small" />
        </template>
        <template v-else>
          <Button as="router-link" to="/login" label="Sign in" size="small" text severity="secondary" class="hidden sm:inline-flex" />
          <Button as="router-link" to="/register" label="Get started" size="small" />
        </template>
        <button
          type="button"
          class="inline-flex h-8 w-8 items-center justify-center rounded-md text-muted hover:bg-subtle md:hidden"
          :aria-expanded="open"
          aria-controls="mobile-nav"
          aria-label="Toggle navigation menu"
          @click="open = !open"
        >
          <i :class="open ? 'pi pi-times' : 'pi pi-bars'" class="text-sm" aria-hidden="true" />
        </button>
      </div>
    </nav>
    <ul v-if="open" id="mobile-nav" class="space-y-1 border-t border-line px-4 py-3 md:hidden">
      <li v-for="l in LINKS" :key="l.href">
        <a :href="l.href" class="block rounded-md px-3 py-2 text-sm text-fg-2 hover:bg-subtle" @click="open = false">{{ l.label }}</a>
      </li>
      <li v-if="!auth.isAuthenticated">
        <router-link to="/login" class="block rounded-md px-3 py-2 text-sm text-fg-2 hover:bg-subtle">Sign in</router-link>
      </li>
    </ul>
  </header>
</template>
