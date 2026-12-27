<script setup>
import AppLogo from '@/components/ui/AppLogo.vue'
import { GITHUB_URL, API_DOCS_URL } from '@/services/config'

const year = new Date().getFullYear()
const COLUMNS = [
  { title: 'Product', links: [{ label: 'Features', href: '#features' }, { label: 'Live demo', href: '#demo' }, { label: 'Metrics', href: '#metrics' }, { label: 'Pricing', href: '#pricing' }] },
  { title: 'Developers', links: [{ label: 'API reference', href: API_DOCS_URL, external: true }, { label: 'GitHub', href: GITHUB_URL, external: true }, { label: 'Report an issue', href: `${GITHUB_URL}/issues`, external: true }] },
  { title: 'Account', links: [{ label: 'Sign in', to: '/login' }, { label: 'Create account', to: '/register' }] },
]
</script>

<template>
  <footer class="border-t border-line">
    <div class="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-[1.5fr_repeat(3,1fr)]">
      <div>
        <AppLogo />
        <p class="mt-3 max-w-xs text-sm text-muted">Grounded, cited AI answers from your own documents. Open source under the MIT license.</p>
      </div>
      <nav v-for="col in COLUMNS" :key="col.title" :aria-label="col.title">
        <h3 class="text-xs font-semibold uppercase tracking-wide text-muted">{{ col.title }}</h3>
        <ul class="mt-3 space-y-2">
          <li v-for="l in col.links" :key="l.label">
            <router-link v-if="l.to" :to="l.to" class="text-sm text-fg-2 hover:text-fg">{{ l.label }}</router-link>
            <a v-else :href="l.href" :target="l.external ? '_blank' : undefined" :rel="l.external ? 'noopener' : undefined" class="text-sm text-fg-2 hover:text-fg">{{ l.label }}</a>
          </li>
        </ul>
      </nav>
    </div>
    <div class="border-t border-line">
      <div class="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 py-5 text-xs text-muted sm:flex-row sm:px-6">
        <p>© {{ year }} QuickQ. Built by Mohit Raj Rathor.</p>
        <a :href="GITHUB_URL" target="_blank" rel="noopener" class="inline-flex items-center gap-1.5 hover:text-fg"><i class="pi pi-github" aria-hidden="true" /> mohitrajrathor/QuickQ</a>
      </div>
    </div>
  </footer>
</template>
