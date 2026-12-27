<script setup>
import { useUiStore } from '@/stores/ui'
import ThemeToggle from '@/components/ui/ThemeToggle.vue'
import UserMenu from './UserMenu.vue'

const ui = useUiStore()
</script>

<template>
  <header class="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-app/85 px-4 backdrop-blur sm:px-6">
    <button
      type="button"
      class="inline-flex h-8 w-8 items-center justify-center rounded-md text-muted hover:bg-subtle hover:text-fg lg:hidden"
      aria-label="Open navigation"
      @click="ui.setMobileNav(true)"
    >
      <i class="pi pi-bars text-sm" aria-hidden="true" />
    </button>
    <nav aria-label="Breadcrumb" class="min-w-0 flex-1">
      <ol class="flex items-center gap-1.5 text-sm">
        <li v-for="(c, i) in ui.crumbs" :key="i" class="flex min-w-0 items-center gap-1.5">
          <i v-if="i > 0" class="pi pi-chevron-right text-[10px] text-muted" aria-hidden="true" />
          <router-link v-if="c.to && i < ui.crumbs.length - 1" :to="c.to" class="truncate text-muted hover:text-fg">{{ c.label }}</router-link>
          <span v-else class="truncate font-medium text-fg" :aria-current="i === ui.crumbs.length - 1 ? 'page' : undefined">{{ c.label }}</span>
        </li>
      </ol>
    </nav>
    <div class="flex items-center gap-1">
      <ThemeToggle />
      <UserMenu />
    </div>
  </header>
</template>
