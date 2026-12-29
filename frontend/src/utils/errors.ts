import axios from 'axios'

export interface ExtractedError {
  status: number | null
  message: string
  isNetwork: boolean
  isUnverified: boolean
}

export function extractApiError(err: unknown, fallback = 'Une erreur est survenue.'): ExtractedError {
  if (axios.isAxiosError(err)) {
    const status = err.response?.status ?? null
    const data = err.response?.data as { detail?: unknown; message?: string } | undefined
    let message = fallback

    if (typeof data?.detail === 'string') {
      message = data.detail
    } else if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const first = data.detail[0] as { msg?: string; loc?: string[] }
      if (first?.msg) message = first.msg
    } else if (typeof data?.message === 'string') {
      message = data.message
    } else if (!err.response) {
      message = 'Serveur inaccessible. Vérifiez votre connexion.'
    }

    const lower = message.toLowerCase()
    const isUnverified =
      status === 403 &&
      (lower.includes('vérif') || lower.includes('verif') || lower.includes('email'))

    return {
      status,
      message,
      isNetwork: !err.response,
      isUnverified,
    }
  }

  if (err instanceof Error) {
    return {
      status: null,
      message: err.message || fallback,
      isNetwork: false,
      isUnverified: false,
    }
  }

  return {
    status: null,
    message: fallback,
    isNetwork: false,
    isUnverified: false,
  }
}
