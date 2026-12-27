// Promise wrapper around PrimeVue's confirm service. The matching
// <ConfirmDialog group="admin" /> is mounted once in AdminLayout.
import { useConfirm } from 'primevue/useconfirm'

export function useConfirmAsync() {
  const confirm = useConfirm()
  return ({ header, message, acceptLabel = 'Confirm', danger = false, icon }) =>
    new Promise((resolve) => {
      let settled = false
      const done = (v) => { if (!settled) { settled = true; resolve(v) } }
      confirm.require({
        group: 'admin',
        header,
        message,
        icon: icon || (danger ? 'pi pi-exclamation-triangle' : 'pi pi-info-circle'),
        acceptProps: { label: acceptLabel, severity: danger ? 'danger' : 'primary', size: 'small' },
        rejectProps: { label: 'Cancel', severity: 'secondary', outlined: true, size: 'small' },
        defaultFocus: danger ? 'reject' : 'accept',
        accept: () => done(true),
        reject: () => done(false),
        onHide: () => done(false),
      })
    })
}
