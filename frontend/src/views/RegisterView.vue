<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import InputText from 'primevue/inputtext'
import Password from 'primevue/password'
import Button from 'primevue/button'
import Message from 'primevue/message'
import AuthShell from '@/components/auth/AuthShell.vue'
import { useAuthStore } from '@/stores/auth'
import { validateEmail, validatePassword, safeRedirect } from '@/utils/validation'
import { NO_POPUP_ARIA } from '@/utils/a11y'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const form = reactive({ email: '', password: '', confirm: '' })
const touched = reactive({ email: false, password: false, confirm: false })
const submitted = ref(false)

const errors = computed(() => ({
  email: validateEmail(form.email),
  password: validatePassword(form.password),
  confirm: !form.confirm ? 'Confirm your password.' : form.confirm !== form.password ? 'Passwords do not match.' : '',
}))
const show = (field) => (touched[field] || submitted.value) && errors.value[field]
const hasErrors = computed(() => Object.values(errors.value).some(Boolean))

async function onSubmit() {
  submitted.value = true
  if (hasErrors.value) return
  const ok = await auth.register(form.email, form.password)
  if (ok) router.replace(safeRedirect(route.query.redirect))
}

onMounted(() => auth.clearError())
</script>

<template>
  <AuthShell title="Create your account" subtitle="Build a cited, document-grounded chatbot in minutes.">
    <Message v-if="auth.error" severity="error" class="mb-5" :closable="false" role="alert">{{ auth.error }}</Message>

    <form class="space-y-5" novalidate @submit.prevent="onSubmit">
      <div>
        <label for="email" class="qq-label">Work email</label>
        <InputText
          id="email"
          v-model="form.email"
          type="email"
          autocomplete="email"
          placeholder="you@company.com"
          class="w-full"
          :invalid="!!show('email')"
          :aria-invalid="!!show('email')"
          :aria-describedby="show('email') ? 'email-error' : undefined"
          autofocus
          @blur="touched.email = true"
        />
        <p v-if="show('email')" id="email-error" class="qq-error">{{ errors.email }}</p>
      </div>
      <div>
        <label for="password" class="qq-label">Password</label>
        <Password
          v-model="form.password"
          input-id="password"
          toggle-mask
          placeholder="At least 8 characters"
          class="w-full"
          input-class="w-full"
          prompt-label="Use 8+ characters with a mix of letters, numbers and symbols"
          weak-label="Weak"
          medium-label="Okay"
          strong-label="Strong"
          :invalid="!!show('password')"
          :input-props="{ ...NO_POPUP_ARIA, 'aria-describedby': 'password-hint', autocomplete: 'new-password' }"
          @blur="touched.password = true"
        />
        <p v-if="show('password')" id="password-hint" class="qq-error">{{ errors.password }}</p>
        <p v-else id="password-hint" class="qq-hint">At least 8 characters.</p>
      </div>
      <div>
        <label for="confirm" class="qq-label">Confirm password</label>
        <Password
          v-model="form.confirm"
          input-id="confirm"
          :feedback="false"
          toggle-mask
          placeholder="Repeat your password"
          class="w-full"
          input-class="w-full"
          :invalid="!!show('confirm')"
          :input-props="{ ...NO_POPUP_ARIA, 'aria-describedby': show('confirm') ? 'confirm-error' : undefined, autocomplete: 'new-password' }"
          @blur="touched.confirm = true"
        />
        <p v-if="show('confirm')" id="confirm-error" class="qq-error">{{ errors.confirm }}</p>
      </div>
      <Button type="submit" label="Create account" class="w-full" :loading="auth.loading" :disabled="auth.loading" />
      <p class="text-center text-xs text-muted">Free and open source. No credit card required.</p>
    </form>

    <template #footer>
      Already have an account?
      <router-link :to="{ name: 'login', query: route.query.redirect ? { redirect: route.query.redirect } : {} }" class="qq-link">Sign in</router-link>
    </template>
  </AuthShell>
</template>
