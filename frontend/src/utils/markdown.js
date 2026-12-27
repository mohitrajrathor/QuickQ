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

// [1], and the full-width variants some models emit (【1】, ［1］, 【1†L3-L5】).
const CITATION = /[[【［](\d{1,2})(?:†[^\]】］\n]{0,40})?[\]】］]/g
const NO_CITE_PARENTS = new Set(['CODE', 'PRE', 'A'])

function citationButton(num) {
  const btn = document.createElement('button')
  btn.type = 'button'
  btn.className = 'qq-cite'
  btn.dataset.cite = String(num)
  btn.setAttribute('aria-label', `Show source ${num}`)
  btn.textContent = String(num)
  return btn
}

function replaceInTextNode(node, sourceCount) {
  const text = node.nodeValue
  const frag = document.createDocumentFragment()
  let last = 0
  for (const match of text.matchAll(CITATION)) {
    const num = Number(match[1])
    if (num < 1 || num > sourceCount) continue
    frag.append(text.slice(last, match.index), citationButton(num))
    last = match.index + match[0].length
  }
  if (!last) return
  frag.append(text.slice(last))
  node.replaceWith(frag)
}

function insideNoCite(node) {
  for (let el = node.parentElement; el; el = el.parentElement) {
    if (NO_CITE_PARENTS.has(el.tagName)) return true
  }
  return false
}

/**
 * Render untrusted markdown to sanitized HTML.
 * Inline citations like [1] become buttons when 1 <= n <= sourceCount. They are inserted by
 * walking the text nodes of the sanitized DOM (never by editing the HTML string), so a "[1]"
 * inside an attribute value cannot break out of it.
 */
export function renderMarkdown(text, sourceCount = 0) {
  if (!text) return ''
  const fragment = DOMPurify.sanitize(marked.parse(String(text)), { ...SANITIZE, RETURN_DOM_FRAGMENT: true })
  if (sourceCount) {
    const walker = document.createTreeWalker(fragment, NodeFilter.SHOW_TEXT)
    const nodes = []
    while (walker.nextNode()) nodes.push(walker.currentNode)
    for (const node of nodes) {
      if (!insideNoCite(node)) replaceInTextNode(node, sourceCount)
    }
  }
  const container = document.createElement('div')
  container.append(fragment)
  return container.innerHTML
}
