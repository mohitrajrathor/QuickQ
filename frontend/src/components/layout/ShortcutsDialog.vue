<script setup>
import Dialog from 'primevue/dialog'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const SHORTCUTS = [
  { keys: ['?'], label: 'Show this help' },
  { keys: ['/'], label: 'Focus search' },
  { keys: ['N'], label: 'New chatbot (on Chatbots page)' },
  { keys: ['Enter'], label: 'Send chat message' },
  { keys: ['Shift', 'Enter'], label: 'New line in chat' },
  { keys: ['Esc'], label: 'Stop generating / close dialogs' },
]
</script>

<template>
  <Dialog :visible="ui.shortcutsOpen" modal header="Keyboard shortcuts" class="w-[26rem] max-w-[95vw]" dismissable-mask @update:visible="ui.setShortcuts">
    <ul class="divide-y divide-line">
      <li v-for="s in SHORTCUTS" :key="s.label" class="flex items-center justify-between py-2.5 text-sm text-fg-2">
        {{ s.label }}
        <span class="flex gap-1"><kbd v-for="k in s.keys" :key="k" class="qq-kbd">{{ k }}</kbd></span>
      </li>
    </ul>
  </Dialog>
</template>
