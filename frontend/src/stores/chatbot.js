import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { chatbotService } from '@/services/chatbots'
import { documentService } from '@/services/documents'
import { apiKeyService } from '@/services/apiKeys'
import { evalService } from '@/services/evals'
import { getErrorMessage } from '@/utils/errors'

const POLL_MS = 3000
const ACTIVE_DOC = ['pending', 'processing']

/** State for the chatbot currently open in the detail view. */
export const useChatbotStore = defineStore('chatbot', () => {
  const bot = ref(null)
  const loading = ref(false)
  const error = ref(null) // { status, message }

  const documents = ref([])
  const docsLoaded = ref(false)
  const keys = ref([])
  const keysLoaded = ref(false)
  const evalRuns = ref([])
  const evalsLoaded = ref(false)
  let pollTimer = null

  const activeKeys = computed(() => keys.value.filter((k) => k.is_active))
  const readyDocs = computed(() => documents.value.filter((d) => d.status === 'ready'))
  const processingDocs = computed(() => documents.value.filter((d) => ACTIVE_DOC.includes(d.status)))

  function reset() {
    stopPolling()
    bot.value = null
    error.value = null
    documents.value = []
    keys.value = []
    evalRuns.value = []
    docsLoaded.value = keysLoaded.value = evalsLoaded.value = false
  }

  async function load(id) {
    if (bot.value?.id !== id) reset()
    loading.value = true
    error.value = null
    try {
      bot.value = await chatbotService.get(id)
    } catch (err) {
      error.value = { status: err.response?.status, message: getErrorMessage(err, 'Could not load this chatbot.') }
    } finally {
      loading.value = false
    }
  }

  async function save(patch) {
    bot.value = await chatbotService.update(bot.value.id, patch)
    return bot.value
  }

  async function loadDocuments() {
    if (!bot.value) return
    const list = await documentService.list(bot.value.id)
    documents.value = list.sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
    docsLoaded.value = true
    schedulePoll()
  }

  function schedulePoll() {
    stopPolling()
    if (processingDocs.value.length) {
      pollTimer = setTimeout(() => loadDocuments().catch(() => schedulePoll()), POLL_MS)
    }
  }

  function stopPolling() {
    if (pollTimer) clearTimeout(pollTimer)
    pollTimer = null
  }

  function upsertDocument(doc) {
    const i = documents.value.findIndex((d) => d.id === doc.id)
    if (i === -1) documents.value.unshift(doc)
    else documents.value[i] = doc
    schedulePoll()
  }

  async function removeDocument(docId) {
    await documentService.remove(bot.value.id, docId)
    documents.value = documents.value.filter((d) => d.id !== docId)
  }

  async function loadKeys() {
    if (!bot.value) return
    keys.value = (await apiKeyService.list(bot.value.id)).sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
    keysLoaded.value = true
  }

  async function createKey(name) {
    const key = await apiKeyService.create(bot.value.id, name)
    keys.value.unshift({ ...key, plaintext_key: undefined })
    return key
  }

  async function revokeKey(keyId) {
    await apiKeyService.revoke(bot.value.id, keyId)
    const k = keys.value.find((x) => x.id === keyId)
    if (k) k.is_active = false
  }

  async function loadEvals() {
    if (!bot.value) return
    evalRuns.value = (await evalService.list(bot.value.id)).sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
    evalsLoaded.value = true
  }

  function addEvalRun(run) {
    evalRuns.value.unshift(run)
  }

  return {
    bot, loading, error, documents, docsLoaded, keys, keysLoaded, evalRuns, evalsLoaded,
    activeKeys, readyDocs, processingDocs,
    load, save, reset, loadDocuments, stopPolling, upsertDocument, removeDocument,
    loadKeys, createKey, revokeKey, loadEvals, addEvalRun,
  }
})
