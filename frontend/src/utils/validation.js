const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

export function validateEmail(value) {
  if (!value?.trim()) return 'Enter your email address.'
  if (!EMAIL_RE.test(value.trim())) return 'Enter a valid email address, like name@company.com.'
  return ''
}

export function validatePassword(value, { min = 8 } = {}) {
  if (!value) return 'Enter a password.'
  if (value.length < min) return `Use at least ${min} characters.`
  return ''
}

export function isValidUrl(value) {
  try {
    const u = new URL(value)
    return u.protocol === 'http:' || u.protocol === 'https:'
  } catch {
    return false
  }
}

/** Only allow same-origin, path-only redirects (prevents open redirects). */
export function safeRedirect(value, fallback = '/dashboard') {
  return typeof value === 'string' && value.startsWith('/') && !value.startsWith('//') ? value : fallback
}
