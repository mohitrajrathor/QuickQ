/**
 * Map API / network errors to human-readable, actionable text.
 * Accepts axios errors or { status, detail, retryAfter } objects (fetch callers).
 */
export function retryAfterSeconds(source) {
  const raw =
    source?.retryAfter ??
    source?.response?.headers?.['retry-after'] ??
    source?.headers?.get?.('Retry-After') ??
    source?.response?.data?.retry_after ??
    source?.response?.data?.detail?.retry_after
  const n = Number.parseInt(raw, 10)
  return Number.isFinite(n) && n > 0 ? n : null
}

function detailToText(detail) {
  if (!detail) return ''
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    // FastAPI / pydantic validation errors
    return detail
      .map((d) => {
        const field = Array.isArray(d.loc) ? d.loc.filter((l) => l !== 'body').join('.') : ''
        const msg = (d.msg || '').replace(/^Value error, /, '')
        return field ? `${field}: ${msg}` : msg
      })
      .filter(Boolean)
      .join('; ')
  }
  if (typeof detail === 'object') return detail.message || detail.detail || ''
  return String(detail)
}

export function formatWait(seconds) {
  if (!seconds) return 'a moment'
  if (seconds < 60) return `${seconds} second${seconds === 1 ? '' : 's'}`
  const m = Math.ceil(seconds / 60)
  return `${m} minute${m === 1 ? '' : 's'}`
}

export function getErrorMessage(err, fallback = 'Something went wrong. Please try again.') {
  if (!err) return fallback
  if (err.name === 'AbortError' || err.code === 'ERR_CANCELED') return 'Request cancelled.'

  const status = err.status ?? err.response?.status
  const detail = detailToText(err.detail ?? err.response?.data?.detail ?? err.response?.data?.message)

  if (!status) {
    if (err.code === 'ECONNABORTED') return 'The server took too long to respond. Please try again.'
    return "Can't reach the QuickQ server. Check your connection and try again."
  }

  switch (status) {
    case 400:
      return detail || 'That request was not valid. Please check the form and try again.'
    case 401:
      return detail && !/not authenticated|could not validate/i.test(detail)
        ? detail
        : 'Your session has expired. Please sign in again.'
    case 403:
      return detail || "You don't have permission to do that."
    case 404:
      return detail || "We couldn't find what you were looking for. It may have been deleted."
    case 409:
      return detail || 'That conflicts with something that already exists.'
    case 413:
      return 'That file is too large. Please upload a smaller file.'
    case 415:
      return 'That file type is not supported.'
    case 422:
      return detail ? `Please fix the following: ${detail}` : 'Some fields are invalid.'
    case 429:
      return `You're sending requests too quickly. Please wait ${formatWait(retryAfterSeconds(err))} and try again.`
    case 502:
    case 504:
      return 'The AI provider is temporarily unavailable. Please try again shortly.'
    case 503:
      return detail || 'QuickQ is temporarily unavailable for maintenance. Please try again later.'
    default:
      return status >= 500
        ? 'The server ran into a problem. Our logs have the details; please try again.'
        : detail || fallback
  }
}
