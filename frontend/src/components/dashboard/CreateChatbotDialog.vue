<script setup>
import { reactive, ref, computed, watch } from 'vue'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Textarea from 'primevue/textarea'
import Button from 'primevue/button'
import Message from 'primevue/message'
import AccessTypePicker from '@/components/chatbot/AccessTypePicker.vue'
import { chatbotService } from '@/services/chatbots'
import { getErrorMessage } from '@/utils/errors'

const visible = defineModel('visible', { type: Boolean, default: false })
const emit = defineEmits(['created'])

const DEFAULT_INSTRUCTIONS = 'You are a helpful assistant. Answer only from the provided documents and cite your sources. If the answer is not in the documents, say so.'
const form = reactive({ name: '', instructions: DEFAULT_INSTRUCTIONS, access_type: 'public' })
const submitted = ref(false)
const saving = ref(false)
const error = ref('')

const nameError = computed(() => {
  const n = form.name.trim()
  if (!n) return 'Give your chatbot a name.'
  if (n.length > 100) return 'Keep the name under 100 characters.'
  return ''
})

watch(visible, (open) => {
  if (open) {
    Object.assign(form, { name: '', instructions: DEFAULT_INSTRUCTIONS, access_type: 'public' })
    submitted.value = false
    error.value = ''
  }
})

async function submit() {
  submitted.value = true
  if (nameError.value) return
  saving.value = true
  error.value = ''
  try {
    const bot = await chatbotService.create({ ...form, name: form.name.trim(), allowed_emails: [] })
    visible.value = false
    emit('created', bot)
  } catch (err) {
    error.value = getErrorMessage(err, 'Could not create the chatbot.')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Dialog v-model:visible="visible" modal header="New chatbot" class="w-[32rem] max-w-[95vw]" :closable="!saving">
    <form id="create-bot" class="space-y-5" novalidate @submit.prevent="submit">
      <Message v-if="error" severity="error" :closable="false">{{ error }}</Message>
      <div>
        <label for="bot-name" class="qq-label">Name</label>
        <InputText id="bot-name" v-model="form.name" class="w-full" placeholder="e.g. Support Assistant" maxlength="100" autofocus :invalid="submitted && !!nameError" aria-describedby="bot-name-msg" />
        <p v-if="submitted && nameError" id="bot-name-msg" class="qq-error">{{ nameError }}</p>
        <p v-else id="bot-name-msg" class="qq-hint">Shown to people chatting with your bot.</p>
      </div>
      <div>
        <label for="bot-instr" class="qq-label">Instructions</label>
        <Textarea id="bot-instr" v-model="form.instructions" rows="4" class="w-full" auto-resize aria-describedby="bot-instr-hint" />
        <p id="bot-instr-hint" class="qq-hint">The system prompt. Describe tone, scope and what to do when unsure. You can change this later.</p>
      </div>
      <div>
        <span class="qq-label">Who can chat?</span>
        <AccessTypePicker v-model="form.access_type" />
      </div>
    </form>
    <template #footer>
      <Button label="Cancel" severity="secondary" text :disabled="saving" @click="visible = false" />
      <Button type="submit" form="create-bot" label="Create chatbot" :loading="saving" />
    </template>
  </Dialog>
</template>
