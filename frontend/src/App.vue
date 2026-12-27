<script setup>
import Toast from 'primevue/toast'
import ConfirmDialog from 'primevue/confirmdialog'
import { useTheme } from '@/composables/useTheme'

useTheme()
</script>

<template>
  <a href="#main" class="qq-skip-link">Skip to content</a>
  <Toast position="bottom-right" />
  <ConfirmDialog />
  <router-view />
</template>
