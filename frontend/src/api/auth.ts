import { api } from './client'
import type {
  AuthConfig,
  AuthResponse,
  LoginPayload,
  RegisterPayload,
  RegisterResponse,
  User,
} from '@/types'

function unwrapUser(data: unknown): User {
  if (data && typeof data === 'object' && 'user' in data) {
    return (data as { user: User }).user
  }
  if (data && typeof data === 'object' && 'data' in data) {
    return (data as { data: User }).data
  }
  return data as User
}

export const authApi = {
  async config(): Promise<AuthConfig> {
    try {
      const { data } = await api.get<AuthConfig>('/auth/config')
      return data
    } catch {
      return { google_enabled: false, google_client_id: null }
    }
  },

  async register(payload: RegisterPayload): Promise<RegisterResponse> {
    const { data } = await api.post<RegisterResponse>('/auth/register', payload)
    return data
  },

  async verifyEmail(token: string): Promise<{ message?: string; user?: User }> {
    const { data } = await api.post<{ message?: string; user?: User }>('/auth/verify-email', {
      token,
    })
    return data
  },

  async resendVerification(email: string): Promise<{ message?: string }> {
    const { data } = await api.post<{ message?: string }>('/auth/resend-verification', { email })
    return data
  },

  async login(payload: LoginPayload): Promise<AuthResponse> {
    const { data } = await api.post<AuthResponse>('/auth/login', payload)
    return data
  },

  async googleLogin(idToken: string, deviceName: string): Promise<AuthResponse> {
    const { data } = await api.post<AuthResponse>('/auth/google', {
      id_token: idToken,
      device_name: deviceName,
    })
    return data
  },

  async logout(): Promise<void> {
    await api.post('/auth/logout')
  },

  async me(): Promise<User> {
    const { data } = await api.get<unknown>('/auth/me')
    return unwrapUser(data)
  },

  async updateMe(payload: {
    name?: string
    default_car_capacity?: number
    llm_provider?: User['llm_provider']
    llm_model?: string | null
    llm_api_key?: string | null
    llm_base_url?: string | null
  }): Promise<User> {
    const { data } = await api.patch<unknown>('/auth/me', payload)
    return unwrapUser(data)
  },
}
