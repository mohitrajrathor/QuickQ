<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import InputText from 'primevue/inputtext'
import Password from 'primevue/password'
import Button from 'primevue/button'
import Message from 'primevue/message'
import AuthShell from '@/components/auth/AuthShell.vue'
import { useAuthStore } from '@/stores/auth'
import { validateEmail, safeRedirect } from '@/utils/validation'
import { NO_POPUP_ARIA } from '@/utils/a11y'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const form = reactive({ email: '', password: '' })
const touched = reactive({ email: false, password: false })
const submitted = ref(false)

const errors = computed(() => ({
  email: validateEmail(form.email),
  password: form.password ? '' : 'Enter your password.',
}))
const show = (field) => (touched[field] || submitted.value) && errors.value[field]
const notice = computed(() => (route.query.expired ? 'Your session expired. Please sign in again to continue.' : ''))

async function onSubmit() {
  submitted.value = true
  if (errors.value.email || errors.value.password) return
  const ok = await auth.login(form.email, form.password)
  if (ok) router.replace(safeRedirect(route.query.redirect))
}

onMounted(() => auth.clearError())
</script>

<template>
  <AuthShell title="Welcome back" subtitle="Sign in to manage your chatbots.">
    <Message v-if="notice && !auth.error" severity="info" class="mb-5" :closable="false">{{ notice }}</Message>
    <Message v-if="auth.error" severity="error" class="mb-5" :closable="false" role="alert">{{ auth.error }}</Message>

    <form class="space-y-5" novalidate @submit.prevent="onSubmit">
      <div>
        <label for="email" class="qq-label">Email</label>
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
          :feedback="false"
          toggle-mask
          autocomplete="current-password"
          placeholder="Your password"
          class="w-full"
          input-class="w-full"
          :invalid="!!show('password')"
          :input-props="{ ...NO_POPUP_ARIA, 'aria-describedby': show('password') ? 'password-error' : undefined, autocomplete: 'current-password' }"
          @blur="touched.password = true"
        />
        <p v-if="show('password')" id="password-error" class="qq-error">{{ errors.password }}</p>
      </div>
      <Button type="submit" label="Sign in" class="w-full" :loading="auth.loading" :disabled="auth.loading" />
    </form>

    <template #footer>
      New to QuickQ?
      <router-link :to="{ name: 'register', query: route.query.redirect ? { redirect: route.query.redirect } : {} }" class="qq-link">Create an account</router-link>
    </template>
  </AuthShell>
</template>
