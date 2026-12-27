<script setup>
// Row actions for a user. Self-actions are disabled with an explanation.
import Button from 'primevue/button'
import Tooltip from 'primevue/tooltip'

const vTooltip = Tooltip
defineProps({
  user: { type: Object, required: true },
  isSelf: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
})
defineEmits(['toggle-active', 'toggle-admin'])
const SELF_HINT = 'You cannot change your own account here'
</script>

<template>
  <div class="flex justify-end gap-1.5">
    <!-- span wrapper keeps the tooltip reachable when the button is disabled -->
    <span v-tooltip.left="isSelf ? SELF_HINT : null" :tabindex="isSelf ? 0 : undefined">
      <Button
        size="small"
        text
        :severity="user.is_admin ? 'secondary' : 'primary'"
        :icon="user.is_admin ? 'pi pi-user-minus' : 'pi pi-user-plus'"
        :label="user.is_admin ? 'Revoke admin' : 'Make admin'"
        :disabled="isSelf || busy"
        :aria-label="`${user.is_admin ? 'Revoke admin from' : 'Grant admin to'} ${user.email}`"
        @click="$emit('toggle-admin', user)"
      />
    </span>
    <span v-tooltip.left="isSelf ? SELF_HINT : null" :tabindex="isSelf ? 0 : undefined">
      <Button
        size="small"
        text
        :severity="user.is_active ? 'danger' : 'success'"
        :icon="user.is_active ? 'pi pi-ban' : 'pi pi-check'"
        :label="user.is_active ? 'Deactivate' : 'Activate'"
        :disabled="isSelf || busy"
        :aria-label="`${user.is_active ? 'Deactivate' : 'Activate'} ${user.email}`"
        @click="$emit('toggle-active', user)"
      />
    </span>
  </div>
</template>
