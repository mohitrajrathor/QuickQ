<script setup>
import { ref, watch } from 'vue'
import Dialog from 'primevue/dialog'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import CopyButton from '@/components/ui/CopyButton.vue'
import { useChatbotStore } from '@/stores/chatbot'
import { useOnboarding } from '@/composables/useOnboarding'
import { getErrorMessage } from '@/utils/errors'

const visible = defineModel('visible', { type: Boolean, default: false })
const emit = defineEmits(['created'])
const store = useChatbotStore()
const { mark } = useOnboarding()

const name = ref('')
const saving = ref(false)
const error = ref('')
const created = ref(null)
const acknowledged = ref(false)

watch(visible, (open) => {
  if (open) {
    name.value = ''
    error.value = ''
    created.value = null
    acknowledged.value = false
  }
})

async function create() {
  if (!name.value.trim()) return
  saving.value = true
  error.value = ''
  try {
    created.value = await store.createKey(name.value.trim())
    mark('key')
    emit('created', created.value)
  } catch (err) {
    error.value = getErrorMessage(err, 'Could not create the key.')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Dialog v-model:visible="visible" modal :header="created ? 'Save your API key' : 'Create API key'" class="w-[32rem] max-w-[95vw]" :closable="!created || acknowledged">
    <form v-if="!created" id="new-key" class="space-y-4" @submit.prevent="create">
      <Message v-if="error" severity="error" :closable="false">{{ error }}</Message>
      <div>
        <label for="key-name" class="qq-label">Key name</label>
        <InputText id="key-name" v-model="name" class="w-full" maxlength="100" placeholder="e.g. Production backend" autofocus aria-describedby="key-name-hint" />
        <p id="key-name-hint" class="qq-hint">A label so you can tell keys apart later.</p>
      </div>
    </form>
    <div v-else class="space-y-4">
      <Message severity="warn" :closable="false">This is the only time the full key is shown. Store it in a secret manager now.</Message>
      <div class="flex items-center gap-2 rounded-md border border-line bg-subtle p-2 pl-3">
        <code class="min-w-0 flex-1 break-all font-mono text-xs text-fg">{{ created.plaintext_key }}</code>
        <CopyButton :text="created.plaintext_key" label="Copy key" show-label success-message="API key copied" />
      </div>
      <label class="flex items-center gap-2 text-sm text-fg-2">
        <input v-model="acknowledged" type="checkbox" class="h-4 w-4 rounded border-line-strong accent-indigo-600" />
        I've copied and stored this key safely
      </label>
    </div>
    <template #footer>
      <template v-if="!created">
        <Button label="Cancel" text severity="secondary" @click="visible = false" />
        <Button type="submit" form="new-key" label="Create key" :loading="saving" :disabled="!name.trim()" />
      </template>
      <Button v-else label="Done" :disabled="!acknowledged" @click="visible = false" />
    </template>
  </Dialog>
</template>
