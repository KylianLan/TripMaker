import axios, { type AxiosInstance } from 'axios'
import { isTauri } from '@/utils/platform'

const TOKEN_KEY = 'tm_auth_token'
const SERVER_OVERRIDE_KEY = 'tm_server_url_override'
const SERVER_CACHED_KEY = 'tm_server_url_cached'

export type AuthEventHandler = () => void

let onUnauthorized: AuthEventHandler | null = null
let onUnverified: AuthEventHandler | null = null
let resolvedBaseUrl: string | null = null
let resolvePromise: Promise<string> | null = null

export function registerAuthHandlers(handlers: {
  onUnauthorized?: AuthEventHandler
  onUnverified?: AuthEventHandler
}): void {
  if (handlers.onUnauthorized) onUnauthorized = handlers.onUnauthorized
  if (handlers.onUnverified) onUnverified = handlers.onUnverified
}

export function normalizeBaseUrl(raw: string): string {
  const trimmed = raw.trim()
  if (!trimmed) return ''
  return trimmed.replace(/\/+$/, '').replace(/\/api\/v1$/, '')
}

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    // ignore storage errors
  }
}

export function getServerOverride(): string {
  try {
    return localStorage.getItem(SERVER_OVERRIDE_KEY) ?? ''
  } catch {
    return ''
  }
}

export function setServerOverride(url: string): void {
  const normalized = normalizeBaseUrl(url)
  try {
    if (normalized) {
      localStorage.setItem(SERVER_OVERRIDE_KEY, normalized)
    } else {
      localStorage.removeItem(SERVER_OVERRIDE_KEY)
    }
    localStorage.removeItem(SERVER_CACHED_KEY)
  } catch {
    // ignore
  }
  resolvedBaseUrl = normalized || null
  api.defaults.baseURL = buildApiBaseUrl(resolvedBaseUrl ?? '')
}

export function getEnvApiCandidates(): string[] {
  const raw = String(import.meta.env.VITE_API_URLS ?? '')
  return raw
    .split(',')
    .map((item: string) => normalizeBaseUrl(item))
    .filter((item: string) => item.length > 0)
}

export function buildApiBaseUrl(origin: string): string {
  const clean = normalizeBaseUrl(origin)
  return clean ? `${clean}/api/v1` : '/api/v1'
}

export function getCurrentServerOrigin(): string {
  if (resolvedBaseUrl !== null) return resolvedBaseUrl
  const override = getServerOverride()
  if (override) return override
  try {
    return localStorage.getItem(SERVER_CACHED_KEY) ?? ''
  } catch {
    return ''
  }
}

export async function probeServerHealth(origin: string, timeoutMs = 2500): Promise<boolean> {
  const cleanOrigin = normalizeBaseUrl(origin)
  if (!cleanOrigin && isTauri()) {
    return false
  }
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const url = `${buildApiBaseUrl(cleanOrigin)}/health`
    const res = await fetch(url, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    })
    if (!res.ok) return false
    const contentType = res.headers.get('content-type') ?? ''
    if (!contentType.includes('application/json')) return false
    const data = (await res.json()) as { status?: string } | null
    return data?.status === 'ok'
  } catch {
    return false
  } finally {
    clearTimeout(timer)
  }
}

/**
 * Resolves the active API origin:
 * 1. Explicit user override in localStorage
 * 2. Cached healthy winner if it responds quickly
 * 3. Probe VITE_API_URLS candidates in parallel/order
 * 4. Same-origin "" (relative /api/v1)
 */
export async function resolveApiBaseUrl(force = false): Promise<string> {
  if (!force && resolvedBaseUrl !== null) return resolvedBaseUrl
  if (!force && resolvePromise) return resolvePromise

  resolvePromise = (async () => {
    const override = normalizeBaseUrl(getServerOverride())
    if (override) {
      resolvedBaseUrl = override
      api.defaults.baseURL = buildApiBaseUrl(override)
      return override
    }

    const candidates = getEnvApiCandidates()
    if (candidates.length === 0) {
      resolvedBaseUrl = ''
      api.defaults.baseURL = '/api/v1'
      return ''
    }

    let cached = ''
    try {
      cached = normalizeBaseUrl(localStorage.getItem(SERVER_CACHED_KEY) ?? '')
    } catch {
      cached = ''
    }

    const ordered = cached && candidates.includes(cached)
      ? [cached, ...candidates.filter((c) => c !== cached)]
      : candidates

    for (const candidate of ordered) {
      const ok = await probeServerHealth(candidate, 2500)
      if (ok) {
        resolvedBaseUrl = candidate
        api.defaults.baseURL = buildApiBaseUrl(candidate)
        try {
          localStorage.setItem(SERVER_CACHED_KEY, candidate)
        } catch {
          // ignore
        }
        return candidate
      }
    }

    // Fallback to cached or first candidate so errors show meaningful URL
    const fallback = cached || candidates[0] || ''
    resolvedBaseUrl = fallback
    api.defaults.baseURL = buildApiBaseUrl(fallback)
    return fallback
  })()

  try {
    return await resolvePromise
  } finally {
    resolvePromise = null
  }
}

export function getFullApiUrl(path: string): string {
  const cleanPath = path.startsWith('/') ? path : `/${path}`
  if (cleanPath.startsWith('/api/')) {
    const origin = getCurrentServerOrigin()
    return origin ? `${origin}${cleanPath}` : cleanPath
  }
  const base = buildApiBaseUrl(getCurrentServerOrigin())
  return `${base}${cleanPath}`
}

export const api: AxiosInstance = axios.create({
  baseURL: buildApiBaseUrl(getCurrentServerOrigin()),
  timeout: 30000,
  headers: {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  },
})

api.interceptors.request.use((config) => {
  const token = getStoredToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  const origin = getCurrentServerOrigin()
  if (origin && !config.url?.startsWith('http')) {
    config.baseURL = buildApiBaseUrl(origin)
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isAxiosError(error)) {
      const status = error.response?.status
      const reqUrl = error.config?.url ?? ''
      const isAuthEntry =
        reqUrl.includes('/auth/login') ||
        reqUrl.includes('/auth/register') ||
        reqUrl.includes('/auth/verify-email') ||
        reqUrl.includes('/auth/google')

      if (status === 401 && !isAuthEntry && getStoredToken()) {
        onUnauthorized?.()
      } else if (status === 403 && !isAuthEntry) {
        const detail = String(
          (error.response?.data as { detail?: unknown; message?: unknown } | undefined)?.detail ??
            (error.response?.data as { detail?: unknown; message?: unknown } | undefined)?.message ??
            '',
        ).toLowerCase()
        if (detail.includes('vérif') || detail.includes('verif') || detail.includes('email')) {
          onUnverified?.()
        }
      }
    }
    return Promise.reject(error)
  },
)
