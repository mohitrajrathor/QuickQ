<script setup>
import { onBeforeUnmount, onMounted } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import Message from 'primevue/message'
import Skeleton from 'primevue/skeleton'
import { useToast } from 'primevue/usetoast'
import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminErrorState from '@/components/admin/AdminErrorState.vue'
import SettingsSection from '@/components/admin/SettingsSection.vue'
import SettingsSaveBar from '@/components/admin/SettingsSaveBar.vue'
import { SETTINGS_SECTIONS } from '@/components/admin/settingsSchema'
import { useSettingsForm } from '@/components/admin/useSettingsForm'
import { useConfirmAsync } from '@/components/admin/useConfirmAsync'

const toast = useToast()
const confirmAsync = useConfirmAsync()
const {
  original, form, loading, saving, loadError, errors, dirtyKeys, isDirty, isValid,
  load, setField, reset, save,
} = useSettingsForm()

// Dangerous toggles require explicit confirmation before they change the form.
async function onRequestChange(field, value, revert) {
  const d = field.danger
  if (d && value === d.when && original.value?.[field.key] !== value) {
    const ok = await confirmAsync({
      header: d.header,
      message: `${d.message} This takes effect when you save.`,
      acceptLabel: d.acceptLabel || 'Continue',
      danger: true,
    })
    if (!ok) {
      revert?.()
      return
    }
  }
  setField(field.key, value)
}

async function onSave() {
  const res = await save()
  if (res.ok) {
    toast.add({ severity: 'success', summary: 'Settings saved', detail: `${res.count} ${res.count === 1 ? 'setting' : 'settings'} updated. Changes apply within ~30s.`, life: 4000 })
  } else if (res.message) {
    toast.add({ severity: 'error', summary: 'Save failed', detail: res.message, life: 6000 })
  }
}

function jumpTo(id) {
  const el = document.getElementById(`section-${id}`)
  el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  el?.querySelector('input, button, [tabindex]')?.focus({ preventScroll: true })
}

function onKeydown(e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault()
    if (isDirty.value && isValid.value && !saving.value) onSave()
  }
}
function onBeforeUnload(e) {
  if (isDirty.value) {
    e.preventDefault()
    e.returnValue = ''
  }
}

onBeforeRouteLeave(() => {
  if (!isDirty.value) return true
  return confirmAsync({
    header: 'Discard unsaved changes?',
    message: `You have ${dirtyKeys.value.size} unsaved ${dirtyKeys.value.size === 1 ? 'change' : 'changes'}. Leaving this page will discard them.`,
    acceptLabel: 'Discard and leave',
    danger: true,
  })
})

onMounted(() => {
  load()
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('beforeunload', onBeforeUnload)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('beforeunload', onBeforeUnload)
})
</script>

<template>
  <div>
    <AdminPageHeader title="Settings" description="Platform-wide controls for models, retrieval, safety and limits." />

    <AdminErrorState v-if="loadError" :message="loadError" :retrying="loading" @retry="load" />

    <div v-else-if="loading" class="space-y-4" aria-busy="true">
      <Skeleton v-for="n in 3" :key="n" height="12rem" />
    </div>

    <div v-else class="grid grid-cols-1 gap-6 xl:grid-cols-[11rem_minmax(0,1fr)]">
      <nav class="hidden xl:block" aria-label="Settings sections">
        <ul class="sticky top-6 space-y-1 text-sm">
          <li v-for="s in SETTINGS_SECTIONS" :key="s.id">
            <a :href="`#section-${s.id}`" @click.prevent="jumpTo(s.id)" class="flex items-center gap-2 rounded-md px-2 py-1.5 text-fg-2 hover:bg-subtle hover:text-fg focus-visible:outline-2 focus-visible:outline-indigo-500">
              <i :class="[s.icon, 'text-xs']" aria-hidden="true" />{{ s.title }}
            </a>
          </li>
        </ul>
      </nav>

      <form class="min-w-0 space-y-6" novalidate @submit.prevent="onSave">
        <Message v-if="original?.maintenance_mode" severity="warn" icon="pi pi-wrench">
          Maintenance mode is on. Chatbots are not answering queries.
        </Message>
        <SettingsSection
          v-for="s in SETTINGS_SECTIONS"
          :key="s.id"
          :section="s"
          :form="form"
          :errors="errors"
          :dirty-keys="dirtyKeys"
          :disabled="saving"
          @request-change="onRequestChange"
        />
        <SettingsSaveBar :count="dirtyKeys.size" :invalid="!isValid" :saving="saving" @save="onSave" @reset="reset" />
      </form>
    </div>
  </div>
</template>
