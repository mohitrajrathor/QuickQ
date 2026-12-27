<script setup>
import { reactive, ref, computed, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { useToast } from 'primevue/usetoast'
import InputText from 'primevue/inputtext'
import Textarea from 'primevue/textarea'
import Button from 'primevue/button'
import AccessTypePicker from './AccessTypePicker.vue'
import EmailListInput from './EmailListInput.vue'
import DangerZone from './DangerZone.vue'
import { useChatbotStore } from '@/stores/chatbot'
import { getErrorMessage } from '@/utils/errors'

const store = useChatbotStore()
const toast = useToast()
const form = reactive({ name: '', instructions: '', access_type: 'public', allowed_emails: [] })
const saving = ref(false)

function snapshot(bot) {
  return { name: bot.name, instructions: bot.instructions, access_type: bot.access_type, allowed_emails: [...(bot.allowed_emails || [])] }
}
function resetForm() {
  Object.assign(form, snapshot(store.bot))
}

const dirty = computed(() => JSON.stringify(form) !== JSON.stringify(snapshot(store.bot)))
const errors = computed(() => ({
  name: !form.name.trim() ? 'Name is required.' : form.name.length > 100 ? 'Keep it under 100 characters.' : '',
  instructions: !form.instructions.trim() ? 'Instructions cannot be empty.' : '',
  emails: form.access_type === 'restricted' && !form.allowed_emails.length ? 'Add at least one email, or nobody will be able to chat.' : '',
}))
const valid = computed(() => !Object.values(errors.value).some(Boolean))

async function save() {
  if (!valid.value) return
  saving.value = true
  try {
    await store.save({ ...form, name: form.name.trim() })
    resetForm()
    toast.add({ severity: 'success', summary: 'Settings saved', life: 2500 })
  } catch (err) {
    toast.add({ severity: 'error', summary: 'Save failed', detail: getErrorMessage(err), life: 5000 })
  } finally {
    saving.value = false
  }
}

watch(() => store.bot, (b) => b && resetForm(), { immediate: true })
const guard = () => !dirty.value || window.confirm('You have unsaved changes. Leave without saving?')
onBeforeRouteLeave(guard)
onBeforeRouteUpdate(guard)
</script>

<template>
  <div class="max-w-3xl space-y-6">
    <form class="qq-card divide-y divide-line" novalidate @submit.prevent="save">
      <div class="space-y-5 p-5">
        <div>
          <label for="s-name" class="qq-label">Name</label>
          <InputText id="s-name" v-model="form.name" class="w-full" maxlength="100" :invalid="!!errors.name" aria-describedby="s-name-msg" />
          <p v-if="errors.name" id="s-name-msg" class="qq-error">{{ errors.name }}</p>
        </div>
        <div>
          <label for="s-instr" class="qq-label">Instructions</label>
          <Textarea id="s-instr" v-model="form.instructions" rows="7" auto-resize class="w-full font-mono !text-[13px]" :invalid="!!errors.instructions" aria-describedby="s-instr-msg" />
          <p v-if="errors.instructions" id="s-instr-msg" class="qq-error">{{ errors.instructions }}</p>
          <p v-else id="s-instr-msg" class="qq-hint">Sent as the system prompt on every message. Tip: tell the bot what to do when the documents don't contain the answer.</p>
        </div>
        <div>
          <span class="qq-label">Access</span>
          <AccessTypePicker v-model="form.access_type" />
        </div>
        <div v-if="form.access_type === 'restricted'">
          <label for="allowed-emails" class="qq-label">Allowed emails</label>
          <EmailListInput v-model="form.allowed_emails" />
          <p v-if="errors.emails" class="qq-error">{{ errors.emails }}</p>
        </div>
      </div>
      <div class="flex items-center justify-end gap-2 bg-subtle/50 px-5 py-3">
        <span v-if="dirty" class="mr-auto text-xs text-amber-700 dark:text-amber-300" aria-live="polite">Unsaved changes</span>
        <Button label="Discard" text severity="secondary" size="small" :disabled="!dirty || saving" @click="resetForm" />
        <Button type="submit" label="Save changes" size="small" :disabled="!dirty || !valid" :loading="saving" />
      </div>
    </form>
    <DangerZone />
  </div>
</template>
