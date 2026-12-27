<script setup>
import { onMounted, onBeforeUnmount } from 'vue'
import Button from 'primevue/button'
import AppLogo from '@/components/ui/AppLogo.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()

// The SPA answers unknown paths with HTTP 200, so tell crawlers not to index this soft 404.
const robots = document.createElement('meta')
robots.name = 'robots'
robots.content = 'noindex'
onMounted(() => document.head.append(robots))
onBeforeUnmount(() => robots.remove())
</script>

<template>
  <main id="main" class="flex min-h-screen flex-col items-center justify-center bg-app px-6 text-center">
    <AppLogo class="mb-10" />
    <p class="font-mono text-sm font-semibold text-accent-fg">404</p>
    <h1 class="mt-2 text-2xl font-semibold tracking-tight text-fg">We couldn't find that page</h1>
    <p class="mt-2 max-w-sm text-sm text-muted">The link may be broken or the page may have moved. Check the address, or head somewhere useful below.</p>
    <div class="mt-6 flex gap-3">
      <Button v-if="auth.isAuthenticated" as="router-link" to="/dashboard" label="Go to dashboard" />
      <Button as="router-link" to="/" label="Back to home" severity="secondary" outlined />
    </div>
  </main>
</template>
