// Dirty-state tracking, validation and persistence for platform settings.
import { computed, ref } from 'vue'
import { adminApi, adminErrorMessage } from '@/services/admin'
import { ALL_FIELDS, validateSettings } from './settingsSchema'

export function useSettingsForm() {
  const original = ref(null)
  const form = ref({})
  const loading = ref(true)
  const saving = ref(false)
  const loadError = ref('')
  const serverErrors = ref({})

  const dirtyKeys = computed(() => {
    if (!original.value) return new Set()
    return new Set(ALL_FIELDS.map((f) => f.key).filter((k) => form.value[k] !== original.value[k]))
  })
  const isDirty = computed(() => dirtyKeys.value.size > 0)
  const errors = computed(() => ({ ...serverErrors.value, ...validateSettings(form.value) }))
  const isValid = computed(() => Object.keys(validateSettings(form.value)).length === 0)

  function hydrate(data) {
    original.value = { ...data }
    form.value = { ...data }
    serverErrors.value = {}
  }

  async function load() {
    loading.value = true
    loadError.value = ''
    try {
      hydrate(await adminApi.getSettings())
    } catch (err) {
      loadError.value = adminErrorMessage(err, 'Could not load settings.')
    } finally {
      loading.value = false
    }
  }

  function setField(key, value) {
    form.value = { ...form.value, [key]: value }
    if (serverErrors.value[key]) {
      const { [key]: _, ...rest } = serverErrors.value
      serverErrors.value = rest
    }
  }

  function reset() {
    if (original.value) hydrate(original.value)
  }

  // Sends only changed fields. Returns { ok, message }.
  async function save() {
    if (!isDirty.value || !isValid.value) return { ok: false }
    saving.value = true
    const patch = Object.fromEntries([...dirtyKeys.value].map((k) => [k, form.value[k]]))
    try {
      hydrate(await adminApi.updateSettings(patch))
      return { ok: true, count: Object.keys(patch).length }
    } catch (err) {
      const detail = err?.response?.data?.detail
      if (Array.isArray(detail)) {
        serverErrors.value = Object.fromEntries(
          detail.filter((d) => Array.isArray(d.loc)).map((d) => [d.loc[d.loc.length - 1], d.msg]),
        )
      }
      return { ok: false, message: adminErrorMessage(err, 'Could not save settings.') }
    } finally {
      saving.value = false
    }
  }

  return { original, form, loading, saving, loadError, errors, dirtyKeys, isDirty, isValid, load, setField, reset, save }
}
