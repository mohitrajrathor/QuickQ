// Server-side paginated table state for admin lists (lazy PrimeVue DataTable).
import { ref, watch } from 'vue'
import { adminErrorMessage } from '@/services/admin'

export function useAdminTable(fetcher, { pageSize = 20, filters = null, debounceMs = 300 } = {}) {
  const items = ref([])
  const total = ref(0)
  const loading = ref(false)
  const error = ref('')
  const page = ref(1)
  const rows = ref(pageSize)
  let seq = 0
  let timer = null

  async function load() {
    const id = ++seq
    loading.value = true
    error.value = ''
    try {
      const params = { ...(filters?.value || {}), page: page.value, pageSize: rows.value }
      const data = await fetcher(params)
      if (id !== seq) return // a newer request superseded this one
      items.value = data?.items || []
      total.value = data?.total || 0
    } catch (err) {
      if (id !== seq) return
      error.value = adminErrorMessage(err, 'Could not load data.')
    } finally {
      if (id === seq) loading.value = false
    }
  }

  function onPage(event) {
    page.value = event.page + 1
    rows.value = event.rows
    load()
  }

  // Replace a row in place after a successful PATCH.
  function replaceItem(updated) {
    const i = items.value.findIndex((x) => x.id === updated?.id)
    if (i !== -1) items.value[i] = { ...items.value[i], ...updated }
  }

  if (filters) {
    watch(filters, () => {
      clearTimeout(timer)
      timer = setTimeout(() => { page.value = 1; load() }, debounceMs)
    }, { deep: true })
  }

  return { items, total, loading, error, page, rows, load, onPage, replaceItem }
}
