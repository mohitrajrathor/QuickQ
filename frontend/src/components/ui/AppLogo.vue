<script setup>
defineProps({
  to: { type: String, default: '/' },
  compact: { type: Boolean, default: false },
})
</script>

<template>
  <router-link :to="to" class="inline-flex items-center gap-2 rounded-md text-fg" aria-label="QuickQ home">
    <svg viewBox="0 0 32 32" class="h-7 w-7 shrink-0" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#4F46E5" />
      <path
        d="M15 7.5a8.5 8.5 0 1 0 4.9 15.45l2.6 2.6a1.25 1.25 0 0 0 1.77-1.77l-2.6-2.6A8.5 8.5 0 0 0 15 7.5Zm0 2.5a6 6 0 1 1 0 12 6 6 0 0 1 0-12Z"
        fill="#fff"
      />
      <path d="M15.8 12.2 13 16.4h2.2l-.9 3.4 3.1-4.4h-2.2l.6-3.2Z" fill="#C7D2FE" />
    </svg>
    <span v-if="!compact" class="text-[15px] font-semibold tracking-tight">QuickQ</span>
  </router-link>
</template>
