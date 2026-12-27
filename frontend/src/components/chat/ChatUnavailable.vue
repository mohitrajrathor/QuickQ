<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import Button from 'primevue/button'

const props = defineProps({
  status: { type: Number, default: 0 },
  message: { type: String, default: '' },
})
const emit = defineEmits(['retry'])
const route = useRoute()

const view = computed(() => {
  if (props.status === 401) {
    return { icon: 'pi pi-lock', title: 'This chatbot is private', text: 'Sign in with an authorized account to start chatting.', login: true }
  }
  if (props.status === 403) {
    return { icon: 'pi pi-ban', title: 'Access restricted', text: "Your account isn't on this chatbot's allow list. Ask its owner to add your email." }
  }
  // 422 = malformed chatbot id in the URL: retrying cannot help, so it reads as "not found".
  if (props.status === 404 || props.status === 422) {
    return { icon: 'pi pi-search', title: 'Chatbot not found', text: 'This chatbot does not exist or has been deactivated.' }
  }
  return { icon: 'pi pi-wifi', title: 'Chat is unavailable', text: props.message, retry: true }
})
</script>

<template>
  <div class="flex flex-col items-center justify-center px-6 text-center" role="status">
    <div class="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-subtle text-muted">
      <i :class="view.icon" aria-hidden="true" />
    </div>
    <h3 class="text-sm font-semibold text-fg">{{ view.title }}</h3>
    <p class="mt-1 max-w-xs text-sm text-muted">{{ view.text }}</p>
    <div class="mt-4 flex gap-2">
      <Button v-if="view.login" as="router-link" :to="{ name: 'login', query: { redirect: route.fullPath } }" label="Sign in" size="small" />
      <Button v-if="view.retry" label="Try again" icon="pi pi-refresh" size="small" severity="secondary" outlined @click="emit('retry')" />
    </div>
  </div>
</template>
