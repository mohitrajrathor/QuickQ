import { ref, computed, unref } from 'vue'
import { sendChat, ChatError } from '@/services/chat'
import { getErrorMessage, retryAfterSeconds, formatWait } from '@/utils/errors'

const MAX_HISTORY = 10
// No new event for this long before the first token usually means Groq is exhausted and the
// slow NVIDIA NIM backup (5-30s to first token) is answering.
const SLOW_WAIT_MS = 4000
let seq = 0
const uid = () => `m${Date.now().toString(36)}${(seq++).toString(36)}`

/**
 * Chat state machine shared by the playground, the standalone widget and the landing demo.
 * @param {object} opts
 * @param {import('vue').Ref<string>|string} opts.chatbotId
 * @param {import('vue').Ref<string>} opts.mode  'standard' | 'agentic'
 * @param {(msg) => void} [opts.onSent]
 */
export function useChat({ chatbotId, mode, onSent } = {}) {
  const messages = ref([])
  const controller = ref(null)
  const isBusy = computed(() => !!controller.value)

  function historyBefore(index) {
    return messages.value
      .slice(0, index)
      .filter((m) => m.role === 'user' || (m.role === 'assistant' && m.status === 'done' && !m.blocked))
      .slice(-MAX_HISTORY)
      .map((m) => ({ role: m.role, content: m.content }))
  }

  async function run(userIndex) {
    const userMsg = messages.value[userIndex]
    const history = historyBefore(userIndex)
    messages.value.push({
      id: uid(),
      role: 'assistant',
      content: '',
      sources: [],
      steps: [],
      status: 'streaming',
      blocked: false,
      mode: unref(mode),
      model: null,
      provider: null,
      slowWait: false,
      fallback_used: false,
      latency_ms: null,
      error: '',
    })
    // Always mutate through the reactive proxy.
    const bot = messages.value[messages.value.length - 1]

    const ac = new AbortController()
    controller.value = ac
    const started = performance.now()
    let slowTimer = null
    const stopSlowTimer = () => {
      clearTimeout(slowTimer)
      bot.slowWait = false
    }
    // Restarted on every step/sources event: only a silent gap before the first token counts as slow.
    const armSlowTimer = () => {
      stopSlowTimer()
      if (!bot.content) slowTimer = setTimeout(() => { bot.slowWait = true }, SLOW_WAIT_MS)
    }
    armSlowTimer()

    try {
      await sendChat({
        chatbotId: unref(chatbotId),
        message: userMsg.content,
        mode: unref(mode),
        history,
        stream: true,
        signal: ac.signal,
        onEvent(type, data) {
          switch (type) {
            case 'step':
              bot.steps.push(data)
              armSlowTimer()
              break
            case 'sources':
              bot.sources = Array.isArray(data) ? data : []
              armSlowTimer()
              break
            case 'token':
              stopSlowTimer()
              bot.content += typeof data === 'string' ? data : data?.t ?? ''
              break
            case 'done':
              Object.assign(bot, {
                mode: data?.mode ?? bot.mode,
                model: data?.model ?? null,
                provider: data?.provider ?? null,
                fallback_used: !!data?.fallback_used,
                latency_ms: data?.latency_ms ?? Math.round(performance.now() - started),
                blocked: !!data?.blocked,
              })
              // A guardrail block replaces any partially streamed text with the server's message.
              if (data?.blocked && data?.message) bot.content = data.message
              break
            case 'error':
              throw new ChatError({ status: 500, message: data?.message || 'The assistant failed to answer.' })
            default:
              break
          }
        },
      })
      bot.status = bot.blocked ? 'blocked' : 'done'
      if (bot.latency_ms == null) bot.latency_ms = Math.round(performance.now() - started)
      if (!bot.content && !bot.blocked) bot.content = "I couldn't find an answer to that in the knowledge base."
    } catch (err) {
      if (err?.name === 'AbortError') {
        bot.status = 'stopped'
      } else if (err?.status === 429) {
        bot.status = 'rate_limited'
        bot.error = `You've hit the rate limit. Please wait ${formatWait(retryAfterSeconds(err))} before sending another message.`
      } else {
        bot.status = 'error'
        bot.error =
          err instanceof ChatError && err.status === 500 && err.message
            ? err.message
            : getErrorMessage(err, 'The assistant could not answer right now.')
      }
    } finally {
      stopSlowTimer()
      controller.value = null
    }
  }

  async function send(text) {
    const content = text.trim()
    if (!content || isBusy.value) return false
    messages.value.push({ id: uid(), role: 'user', content })
    onSent?.(content)
    await run(messages.value.length - 1)
    return true
  }

  function stop() {
    controller.value?.abort()
  }

  /** Re-run the last user message, replacing the last assistant reply. */
  async function retry() {
    if (isBusy.value) return
    const last = messages.value[messages.value.length - 1]
    if (last?.role === 'assistant') messages.value.pop()
    const idx = messages.value.findLastIndex((m) => m.role === 'user')
    if (idx === -1) return
    messages.value.splice(idx + 1)
    await run(idx)
  }

  function reset() {
    stop()
    messages.value = []
  }

  return { messages, isBusy, send, stop, retry, reset }
}
