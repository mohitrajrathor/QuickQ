// Display formatters shared by admin components. All tolerate null/undefined.
const nf = new Intl.NumberFormat('en-US')
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 })

export const DASH = '—'
const isNum = (v) => typeof v === 'number' && Number.isFinite(v)

export function formatNumber(v) {
  return isNum(v) ? nf.format(v) : DASH
}

export function formatCompact(v) {
  if (!isNum(v)) return DASH
  return Math.abs(v) < 10000 ? nf.format(v) : compact.format(v)
}

// Rates arrive as fractions (0..1).
export function formatPercent(v, digits = 1) {
  if (!isNum(v)) return DASH
  const pct = v * 100
  if (pct > 0 && pct < 0.1) return '<0.1%'
  return `${pct.toFixed(digits)}%`
}

export function formatLatency(ms) {
  if (!isNum(ms)) return DASH
  if (ms === 0) return '0 ms'
  if (ms < 1) return '<1 ms'
  if (ms < 1000) return `${Math.round(ms)} ms`
  return `${(ms / 1000).toFixed(ms < 10000 ? 2 : 1)} s`
}

export function formatUsd(v) {
  if (!isNum(v)) return DASH
  if (v > 0 && v < 0.01) return '<$0.01'
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(v)
}

export function formatScore(v) {
  return isNum(v) ? v.toFixed(2) : DASH
}

export function formatDateTime(iso) {
  if (!iso) return DASH
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return DASH
  return d.toLocaleString('en-US', {
    month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

export function formatDate(iso) {
  if (!iso) return DASH
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return DASH
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

// Axis label for a time bucket; hourly buckets for 24h, daily otherwise.
export function formatBucket(iso, range) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return String(iso)
  return range === '24h'
    ? d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

export function formatRelative(date, now = Date.now()) {
  if (!date) return 'never'
  const s = Math.max(0, Math.round((now - new Date(date).getTime()) / 1000))
  if (s < 5) return 'just now'
  if (s < 60) return `${s}s ago`
  const m = Math.round(s / 60)
  if (m < 60) return `${m}m ago`
  return `${Math.round(m / 60)}h ago`
}

// Query-log status -> PrimeVue Tag severity + label (never color alone).
export const QUERY_STATUS = {
  ok: { label: 'OK', severity: 'success', icon: 'pi pi-check' },
  blocked_input: { label: 'Blocked (input)', severity: 'warn', icon: 'pi pi-shield' },
  blocked_output: { label: 'Blocked (output)', severity: 'warn', icon: 'pi pi-shield' },
  error: { label: 'Error', severity: 'danger', icon: 'pi pi-times-circle' },
  rate_limited: { label: 'Rate limited', severity: 'info', icon: 'pi pi-stopwatch' },
}
