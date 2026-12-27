<script setup>
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import ChatPanel from '@/components/chat/ChatPanel.vue'
import ThemeToggle from '@/components/ui/ThemeToggle.vue'

const route = useRoute()
const id = computed(() => String(route.params.id))
const embedded = computed(() => {
  try {
    return window.self !== window.top || route.query.embed === '1'
  } catch {
    return true
  }
})
const name = ref('')

function onInfo(info) {
  name.value = info?.name || ''
  if (name.value) document.title = `${name.value} · QuickQ`
}
</script>

<template>
  <div class="flex h-dvh flex-col bg-app" :class="embedded ? 'p-0' : 'p-0 sm:p-6'">
    <main id="main" class="mx-auto flex w-full max-w-3xl flex-1 flex-col">
      <ChatPanel :chatbot-id="id" show-meta class="flex-1 !rounded-none sm:!rounded-lg" body-class="flex-1 min-h-0" @info="onInfo" />
    </main>
    <footer v-if="!embedded" class="mx-auto mt-3 hidden w-full max-w-3xl items-center justify-between text-xs text-muted sm:flex">
      <router-link to="/" class="hover:text-fg">Powered by <span class="font-semibold">QuickQ</span></router-link>
      <ThemeToggle />
    </footer>
  </div>
</template>
