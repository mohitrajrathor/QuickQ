import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useUiStore = defineStore('ui', () => {
  /** Breadcrumb trail for the top bar: [{ label, to? }] */
  const crumbs = ref([])
  const mobileNavOpen = ref(false)
  const shortcutsOpen = ref(false)

  function setCrumbs(list) {
    crumbs.value = list
  }
  function setMobileNav(value) {
    mobileNavOpen.value = value
  }
  function setShortcuts(value) {
    shortcutsOpen.value = value
  }

  return { crumbs, mobileNavOpen, shortcutsOpen, setCrumbs, setMobileNav, setShortcuts }
})
