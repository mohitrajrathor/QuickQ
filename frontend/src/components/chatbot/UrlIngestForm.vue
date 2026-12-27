<script setup>
import { ref, computed } from 'vue'
import { useToast } from 'primevue/usetoast'
import InputText from 'primevue/inputtext'
import Button from 'primevue/button'
import { documentService } from '@/services/documents'
import { useChatbotStore } from '@/stores/chatbot'
import { useOnboarding } from '@/composables/useOnboarding'
import { getErrorMessage } from '@/utils/errors'
import { isValidUrl } from '@/utils/validation'

const store = useChatbotStore()
const toast = useToast()
const { mark } = useOnboarding()
const url = ref('')
const touched = ref(false)
const saving = ref(false)
const error = computed(() => (url.value && !isValidUrl(url.value.trim()) ? 'Enter a full URL starting with http:// or https://' : ''))

async function submit() {
  touched.value = true
  if (!url.value.trim() || error.value) return
  saving.value = true
  try {
    const doc = await documentService.ingestUrl(store.bot.id, url.value.trim())
    store.upsertDocument(doc)
    mark('upload')
    toast.add({ severity: 'success', summary: 'URL added', detail: 'The page is being fetched and indexed.', life: 4000 })
    url.value = ''
    touched.value = false
  } catch (err) {
    toast.add({ severity: 'error', summary: 'Could not add URL', detail: getErrorMessage(err), life: 6000 })
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <form class="qq-card flex flex-col p-5" novalidate @submit.prevent="submit">
    <h3 class="text-sm font-semibold text-fg">Import from a URL</h3>
    <p class="mt-1 text-xs text-muted">We fetch the page, extract readable text and index it.</p>
    <label for="ingest-url" class="sr-only">Page URL</label>
    <InputText id="ingest-url" v-model="url" type="url" placeholder="https://docs.example.com/guide" class="mt-4 w-full" :invalid="touched && !!error" aria-describedby="ingest-url-msg" @blur="touched = true" />
    <p v-if="touched && error" id="ingest-url-msg" class="qq-error">{{ error }}</p>
    <Button type="submit" label="Add URL" icon="pi pi-link" class="mt-3 self-start" size="small" :loading="saving" :disabled="!url.trim() || !!error" />
  </form>
</template>
