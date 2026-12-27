<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useToast } from 'primevue/usetoast'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import { chatbotService } from '@/services/chatbots'
import { useChatbotStore } from '@/stores/chatbot'
import { getErrorMessage } from '@/utils/errors'

const store = useChatbotStore()
const router = useRouter()
const toast = useToast()
const toggling = ref(false)
const deleteOpen = ref(false)
const confirmName = ref('')
const deleting = ref(false)

async function toggleActive() {
  toggling.value = true
  const next = !store.bot.is_active
  try {
    await store.save({ is_active: next })
    toast.add({ severity: 'success', summary: next ? 'Chatbot activated' : 'Chatbot paused', detail: next ? 'It is answering again.' : 'The chat API and widget now reject messages.', life: 4000 })
  } catch (err) {
    toast.add({ severity: 'error', summary: 'Update failed', detail: getErrorMessage(err), life: 5000 })
  } finally {
    toggling.value = false
  }
}

async function remove() {
  deleting.value = true
  try {
    await chatbotService.remove(store.bot.id)
    toast.add({ severity: 'success', summary: 'Chatbot deleted', life: 3000 })
    deleteOpen.value = false
    // Leave the page before clearing the store: this view still renders store.bot until then.
    await router.replace('/dashboard')
    store.reset()
  } catch (err) {
    toast.add({ severity: 'error', summary: 'Delete failed', detail: getErrorMessage(err), life: 5000 })
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <section class="rounded-lg border border-red-200 bg-surface dark:border-red-500/30" aria-labelledby="danger-title">
    <h2 id="danger-title" class="border-b border-red-200 px-5 py-3 text-sm font-semibold text-red-700 dark:border-red-500/30 dark:text-red-400">Danger zone</h2>
    <div class="flex flex-col gap-3 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <p class="text-sm font-medium text-fg">{{ store.bot?.is_active ? 'Pause chatbot' : 'Resume chatbot' }}</p>
        <p class="text-xs text-muted">Paused chatbots keep their data but stop answering. You can resume any time.</p>
      </div>
      <Button :label="store.bot?.is_active ? 'Pause' : 'Resume'" severity="secondary" outlined size="small" :loading="toggling" @click="toggleActive" />
    </div>
    <div class="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <p class="text-sm font-medium text-fg">Delete chatbot</p>
        <p class="text-xs text-muted">Permanently removes documents, embeddings, API keys and evaluations.</p>
      </div>
      <Button label="Delete…" severity="danger" outlined size="small" @click="(deleteOpen = true), (confirmName = '')" />
    </div>
    <Dialog v-model:visible="deleteOpen" modal header="Delete chatbot" class="w-[28rem] max-w-[95vw]">
      <p class="text-sm text-fg-2">This cannot be undone. Type <strong class="font-mono">{{ store.bot?.name }}</strong> to confirm.</p>
      <label for="confirm-name" class="sr-only">Chatbot name</label>
      <InputText id="confirm-name" v-model="confirmName" class="mt-3 w-full" autocomplete="off" />
      <template #footer>
        <Button label="Cancel" text severity="secondary" @click="deleteOpen = false" />
        <Button label="Delete permanently" severity="danger" :disabled="!store.bot || confirmName !== store.bot.name" :loading="deleting" @click="remove" />
      </template>
    </Dialog>
  </section>
</template>
