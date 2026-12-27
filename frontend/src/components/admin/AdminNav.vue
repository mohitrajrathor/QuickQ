<script setup>
// Primary admin navigation. RouterLink sets aria-current="page" on the active item.
defineProps({ orientation: { type: String, default: 'vertical' } })
defineEmits(['navigate'])

const SECTIONS = [
  {
    label: 'Monitor',
    items: [
      { to: { name: 'admin-overview' }, label: 'Overview', icon: 'pi pi-chart-bar', exact: true },
      { to: { name: 'admin-query-logs' }, label: 'Query logs', icon: 'pi pi-list' },
    ],
  },
  {
    label: 'Manage',
    items: [
      { to: { name: 'admin-users' }, label: 'Users', icon: 'pi pi-users' },
      { to: { name: 'admin-chatbots' }, label: 'Chatbots', icon: 'pi pi-comments' },
    ],
  },
  {
    label: 'Configure',
    items: [
      { to: { name: 'admin-settings' }, label: 'Settings', icon: 'pi pi-sliders-h' },
      { to: { name: 'admin-audit-log' }, label: 'Audit log', icon: 'pi pi-history' },
    ],
  },
]
const linkBase = 'flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-500'
const linkIdle = 'text-fg-2 hover:bg-subtle hover:text-fg'
const linkActive = 'bg-accent-soft font-medium text-accent-fg'
</script>

<template>
  <nav aria-label="Admin">
    <ul v-if="orientation === 'horizontal'" class="flex gap-1 overflow-x-auto px-4 py-2">
      <template v-for="section in SECTIONS" :key="section.label">
        <li v-for="item in section.items" :key="item.label" class="shrink-0">
          <RouterLink v-slot="{ href, navigate, isActive, isExactActive }" :to="item.to" custom>
            <a
              :href="href"
              :aria-current="(item.exact ? isExactActive : isActive) ? 'page' : undefined"
              :class="[linkBase, (item.exact ? isExactActive : isActive) ? linkActive : linkIdle]"
              @click="navigate"
            >
              <i :class="[item.icon, 'text-sm']" aria-hidden="true" />{{ item.label }}
            </a>
          </RouterLink>
        </li>
      </template>
    </ul>
    <div v-else class="space-y-5">
      <div v-for="section in SECTIONS" :key="section.label">
        <p class="mb-1 px-2.5 text-[0.7rem] font-semibold uppercase tracking-wider text-muted">{{ section.label }}</p>
        <ul class="space-y-0.5">
          <li v-for="item in section.items" :key="item.label">
            <RouterLink v-slot="{ href, navigate, isActive, isExactActive }" :to="item.to" custom>
              <a
                :href="href"
                :aria-current="(item.exact ? isExactActive : isActive) ? 'page' : undefined"
                :class="[linkBase, (item.exact ? isExactActive : isActive) ? linkActive : linkIdle]"
                @click="(e) => { navigate(e); $emit('navigate') }"
              >
                <i :class="[item.icon, 'text-sm']" aria-hidden="true" />{{ item.label }}
              </a>
            </RouterLink>
          </li>
        </ul>
      </div>
    </div>
  </nav>
</template>
