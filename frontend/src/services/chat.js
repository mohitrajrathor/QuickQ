import api, { refreshAccessToken } from './api'
import { API_BASE_URL } from './config'
import { tokens } from './tokens'

export class ChatError extends Error {
  constructor({ status = 0, detail = '', retryAfter = null, message = '' } = {}) {
    super(message || detail || `Request failed (${status})`)
    this.name = 'ChatError'
    this.status = status
    this.detail = detail
    this.retryAfter = retryAfter
  }
}

/** Public widget metadata: {id, name, access_type, agentic_enabled, welcome_message}. */
export const getChatInfo = (chatbotId) => api.get(`/chat/web/${chatbotId}/info`).then((r) => r.data)

/** Parse one SSE block ("event: x\ndata: y") into {event, data}. */
function parseBlock(block) {
  let event = 'message'
  const data = []
  for (const line of block.split(/\r?\n/)) {
    if (!line || line.startsWith(':')) continue
    const idx = line.indexOf(':')
    const field = idx === -1 ? line : line.slice(0, idx)
    let value = idx === -1 ? '' : line.slice(idx + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'event') event = value
    else if (field === 'data') data.push(value)
  }
  if (!data.length) return null
  const raw = data.join('\n')
  try {
    return { event, data: JSON.parse(raw) }
  } catch {
    return { event, data: raw }
  }
}

async function readSSE(response, onEvent) {
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split(/\r?\n\r?\n/)
    buffer = parts.pop() ?? ''
    for (const part of parts) {
      const evt = parseBlock(part)
      if (evt) onEvent(evt.event, evt.data)
    }
  }
  buffer += decoder.decode()
  if (buffer.trim()) {
    const evt = parseBlock(buffer)
    if (evt) onEvent(evt.event, evt.data)
  }
}

/** Replay a non-streaming JSON response through the same event callbacks. */
function replayJson(json, onEvent) {
  for (const step of json.steps || []) onEvent('step', step)
  onEvent('sources', json.sources || [])
  if (json.answer) onEvent('token', { t: json.answer })
  onEvent('done', {
    mode: json.mode,
    model: json.model,
    provider: json.provider,
    fallback_used: json.fallback_used,
    latency_ms: json.latency_ms,
    blocked: json.blocked,
  })
}

async function toChatError(response) {
  let detail = ''
  let bodyRetry = null
  try {
    const body = await response.json()
    detail = typeof body.detail === 'string' ? body.detail : body.detail?.message || body.message || ''
    bodyRetry = body.retry_after ?? body.detail?.retry_after ?? null
  } catch {
    /* non-JSON error */
  }
  return new ChatError({
    status: response.status,
    detail,
    retryAfter: response.headers.get('Retry-After') ?? bodyRetry,
  })
}

/**
 * Send a message to the public web chat endpoint.
 * Streams via SSE when stream=true; falls back to JSON if the server responds with JSON.
 * onEvent(type, data) receives: step | sources | token | done | error.
 */
export async function sendChat({ chatbotId, message, mode, history = [], stream = true, signal, onEvent }) {
  const body = JSON.stringify({ message, mode, history, stream })

  const doFetch = () => {
    const headers = {
      'Content-Type': 'application/json',
      Accept: stream ? 'text/event-stream' : 'application/json',
    }
    if (tokens.access) headers.Authorization = `Bearer ${tokens.access}`
    return fetch(`${API_BASE_URL}/chat/web/${chatbotId}`, { method: 'POST', headers, body, signal })
  }

  let response
  try {
    response = await doFetch()
    if (response.status === 401 && tokens.refresh) {
      try {
        await refreshAccessToken()
        response = await doFetch()
      } catch (refreshErr) {
        if (refreshErr.name === 'AbortError') throw refreshErr
        /* keep the original 401 response */
      }
    }
  } catch (err) {
    if (err.name === 'AbortError') throw err
    if (err instanceof ChatError) throw err
    throw new ChatError({ status: 0, message: err.message })
  }

  if (!response.ok) throw await toChatError(response)

  const contentType = response.headers.get('Content-Type') || ''
  if (contentType.includes('text/event-stream') && response.body) {
    await readSSE(response, onEvent)
  } else {
    replayJson(await response.json(), onEvent)
  }
}
