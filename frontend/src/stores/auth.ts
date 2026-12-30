import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { authApi } from '@/api/auth'
import { getStoredToken, setStoredToken } from '@/api/client'
import type { LoginPayload, RegisterPayload, User } from '@/types'

const PENDING_EMAIL_KEY = 'tm_pending_verify_email'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(getStoredToken())
  const user = ref<User | null>(null)
  const pendingVerifyEmail = ref<string>(localStorage.getItem(PENDING_EMAIL_KEY) ?? '')
  const googleEnabled = ref(false)
  const googleClientId = ref<string | null>(null)
  const initialized = ref(false)
  const loading = ref(false)

  const isAuthenticated = computed(() => Boolean(token.value))
  const isVerified = computed(() => {
    if (!user.value) return false
    if (typeof user.value.email_verified === 'boolean') return user.value.email_verified
    return Boolean(user.value.email_verified_at)
  })

  function setSession(newToken: string, newUser: User): void {
    token.value = newToken
    user.value = newUser
    setStoredToken(newToken)
    if (newUser.email) {
      pendingVerifyEmail.value = newUser.email
      localStorage.setItem(PENDING_EMAIL_KEY, newUser.email)
    }
  }

  function clearSession(): void {
    token.value = null
    user.value = null
    setStoredToken(null)
  }

  async function loadConfig(): Promise<void> {
    const cfg = await authApi.config()
    googleEnabled.value = Boolean(cfg.google_enabled)
    googleClientId.value = cfg.google_client_id ?? null
  }

  async function init(): Promise<void> {
    if (initialized.value) return
    initialized.value = true
    await loadConfig()
    if (token.value) {
      try {
        user.value = await authApi.me()
      } catch {
        // Keep session if offline; 401 interceptor clears it automatically
      }
    }
  }

  async function login(payload: LoginPayload): Promise<User> {
    loading.value = true
    try {
      const res = await authApi.login(payload)
      setSession(res.token, {
        ...res.user,
        email_verified: res.user.email_verified ?? true,
      })
      return user.value!
    } finally {
      loading.value = false
    }
  }

  async function loginWithGoogle(idToken: string, deviceName: string): Promise<User> {
    loading.value = true
    try {
      const res = await authApi.googleLogin(idToken, deviceName)
      setSession(res.token, {
        ...res.user,
        email_verified: res.user.email_verified ?? true,
      })
      return user.value!
    } finally {
      loading.value = false
    }
  }

  async function register(payload: RegisterPayload): Promise<User> {
    loading.value = true
    try {
      const res = await authApi.register(payload)
      pendingVerifyEmail.value = payload.email
      localStorage.setItem(PENDING_EMAIL_KEY, payload.email)
      user.value = res.user
      return res.user
    } finally {
      loading.value = false
    }
  }

  async function verifyEmail(verifyToken: string): Promise<void> {
    loading.value = true
    try {
      const res = await authApi.verifyEmail(verifyToken)
      if (res.user) {
        user.value = { ...res.user, email_verified: true }
      } else if (user.value) {
        user.value = {
          ...user.value,
          email_verified: true,
          email_verified_at: new Date().toISOString(),
        }
      }
    } finally {
      loading.value = false
    }
  }

  async function resendVerification(email?: string): Promise<void> {
    const target = email || pendingVerifyEmail.value || user.value?.email
    if (!target) throw new Error('Adresse e-mail manquante.')
    await authApi.resendVerification(target)
  }

  async function fetchMe(): Promise<User | null> {
    if (!token.value) return null
    const me = await authApi.me()
    user.value = me
    return me
  }

  async function updateProfile(payload: {
    name?: string
    default_car_capacity?: number
    llm_provider?: User['llm_provider']
    llm_model?: string | null
    llm_api_key?: string | null
    llm_base_url?: string | null
  }): Promise<User> {
    loading.value = true
    try {
      const updated = await authApi.updateMe(payload)
      user.value = updated
      return updated
    } finally {
      loading.value = false
    }
  }

  async function logout(): Promise<void> {
    try {
      if (token.value) await authApi.logout()
    } catch {
      // Always clear locally
    } finally {
      clearSession()
    }
  }

  return {
    token,
    user,
    pendingVerifyEmail,
    googleEnabled,
    googleClientId,
    initialized,
    loading,
    isAuthenticated,
    isVerified,
    init,
    loadConfig,
    login,
    loginWithGoogle,
    register,
    verifyEmail,
    resendVerification,
    fetchMe,
    updateProfile,
    logout,
    clearSession,
  }
})
