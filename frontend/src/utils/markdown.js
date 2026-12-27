import { marked } from 'marked'
import DOMPurify from 'dompurify'

marked.setOptions({ gfm: true, breaks: true })

// Open links safely in a new tab.
DOMPurify.addHook('afterSanitizeAttributes', (node) => {
  if (node.tagName === 'A') {
    node.setAttribute('target', '_blank')
    node.setAttribute('rel', 'noopener noreferrer nofollow')
  }
})

const SANITIZE = {
  ALLOWED_TAGS: [
    'p', 'br', 'strong', 'em', 'b', 'i', 'del', 'code', 'pre', 'blockquote', 'ul', 'ol', 'li',
    'h1', 'h2', 'h3', 'h4', 'a', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'hr', 'span',
  ],
  ALLOWED_ATTR: ['href', 'title', 'target', 'rel'],
  ALLOW_DATA_ATTR: false,
}

/**
 * Render untrusted markdown to sanitized HTML.
 * Inline citations like [1] become buttons when 1 <= n <= sourceCount
 * (inserted after sanitization; the inserted markup is static).
 */
export function renderMarkdown(text, sourceCount = 0) {
  if (!text) return ''
  const html = DOMPurify.sanitize(marked.parse(String(text)), SANITIZE)
  if (!sourceCount) return html
  // Skip citations inside <code>/<pre> segments.
  return html
    .split(/(<pre[\s\S]*?<\/pre>|<code>[\s\S]*?<\/code>)/g)
    .map((seg, i) =>
      i % 2 === 1
        ? seg
        : seg.replace(/\[(\d{1,2})\]/g, (match, n) => {
            const num = Number(n)
            if (num < 1 || num > sourceCount) return match
            return `<button type="button" class="qq-cite" data-cite="${num}" aria-label="Show source ${num}">${num}</button>`
          }),
    )
    .join('')
}
