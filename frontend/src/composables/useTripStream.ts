import { onUnmounted, ref } from 'vue'
import { getFullApiUrl, getStoredToken } from '@/api/client'
import { tripsApi } from '@/api/trips'
import type { GenerationJobStatus, GenerationSseEvent } from '@/types'

const STATUS_PROGRESS: Record<GenerationJobStatus, number> = {
  queued: 10,
  fetching_pois: 25,
  llm_selecting: 55,
  routing: 85,
  completed: 100,
  failed: 100,
}

const STATUS_MESSAGES: Record<GenerationJobStatus, string> = {
  queued: 'En attente dans la file de génération...',
  fetching_pois: "Collecte des points d'intérêt hors zones évitées...",
  llm_selecting: "Sélection de l'itinéraire et rédaction des récits...",
  routing: 'Calcul du tracé routier et des liens GPS...',
  completed: 'Voyage prêt.',
  failed: 'La génération a échoué.',
}

export function useTripStream() {
  const status = ref<GenerationJobStatus>('queued')
  const progress = ref(0)
  const message = ref('')
  const tripId = ref<number | null>(null)
  const error = ref<string | null>(null)
  const streaming = ref(false)
  const usingPolling = ref(false)

  let abortController: AbortController | null = null
  let pollTimer: number | null = null
  let stopped = false

  function stop(): void {
    stopped = true
    if (abortController) {
      abortController.abort()
      abortController = null
    }
    if (pollTimer !== null) {
      clearTimeout(pollTimer)
      pollTimer = null
    }
    streaming.value = false
  }

  function applyEvent(eventName: string, payload: GenerationSseEvent): GenerationJobStatus {
    if (payload.status) {
      status.value = payload.status
      progress.value = payload.progress ?? STATUS_PROGRESS[payload.status] ?? progress.value
      message.value = payload.message ?? STATUS_MESSAGES[payload.status] ?? message.value
    } else if (payload.message) {
      message.value = payload.message
    }
    if (typeof payload.progress === 'number') {
      progress.value = payload.progress
    }
    if (payload.trip_id != null) {
      tripId.value = Number(payload.trip_id)
    }
    if (eventName === 'error' || payload.status === 'failed') {
      error.value = payload.error || payload.message || 'La génération a échoué.'
      status.value = 'failed'
    }
    return status.value
  }

  function startPolling(
    jobId: string,
    onCompleted?: (id: number) => void,
    onFailed?: (msg: string) => void,
  ): void {
    usingPolling.value = true
    const tick = async () => {
      if (stopped) return
      try {
        const job = await tripsApi.getJobStatus(jobId)
        status.value = job.status
        progress.value = job.progress ?? STATUS_PROGRESS[job.status] ?? progress.value
        message.value = job.message ?? STATUS_MESSAGES[job.status] ?? message.value

        if (job.status === 'completed' && job.trip_id != null) {
          tripId.value = job.trip_id
          streaming.value = false
          onCompleted?.(job.trip_id)
          return
        }
        if (job.status === 'failed') {
          const msg = job.error_message || job.message || 'La génération a échoué.'
          error.value = msg
          streaming.value = false
          onFailed?.(msg)
          return
        }
      } catch {
        // Keep trying briefly unless user cancels
      }
      if (!stopped) {
        pollTimer = window.setTimeout(tick, 2000)
      }
    }
    pollTimer = window.setTimeout(tick, 1500)
  }

  async function start(
    jobId: string,
    callbacks?: {
      onCompleted?: (id: number) => void
      onFailed?: (msg: string) => void
    },
  ): Promise<void> {
    stop()
    stopped = false
    streaming.value = true
    usingPolling.value = false
    error.value = null
    tripId.value = null
    status.value = 'queued'
    progress.value = 10
    message.value = STATUS_MESSAGES.queued

    const url = getFullApiUrl(`/trips/generate/${encodeURIComponent(jobId)}/stream`)
    const token = getStoredToken()
    abortController = new AbortController()
    let latestStatus: GenerationJobStatus = 'queued'

    try {
      const response = await fetch(url, {
        method: 'GET',
        headers: {
          Accept: 'text/event-stream',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        signal: abortController.signal,
      })

      if (!response.ok || !response.body) {
        throw new Error(`HTTP ${response.status}`)
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buffer = ''

      while (!stopped) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const blocks = buffer.split(/\r?\n\r?\n/)
        buffer = blocks.pop() ?? ''

        for (const block of blocks) {
          const lines = block.split(/\r?\n/)
          let eventName = 'message'
          const dataLines: string[] = []
          for (const line of lines) {
            if (line.startsWith(':')) continue
            if (line.startsWith('event:')) {
              eventName = line.slice(6).trim()
            } else if (line.startsWith('data:')) {
              dataLines.push(line.slice(5).trim())
            }
          }
          if (dataLines.length === 0) continue
          const rawData = dataLines.join('\n')
          try {
            const parsed = JSON.parse(rawData) as GenerationSseEvent
            latestStatus = applyEvent(eventName, parsed)
            if (latestStatus === 'completed' && tripId.value != null) {
              streaming.value = false
              callbacks?.onCompleted?.(tripId.value)
              return
            }
            if (latestStatus === 'failed') {
              streaming.value = false
              callbacks?.onFailed?.(error.value ?? 'La génération a échoué.')
              return
            }
          } catch {
            // Ignore malformed chunk
          }
        }
      }

      // Stream ended unexpectedly without terminal event -> fallback to polling
      if (!stopped && latestStatus !== 'completed' && latestStatus !== 'failed') {
        startPolling(jobId, callbacks?.onCompleted, callbacks?.onFailed)
      }
    } catch {
      if (stopped) return
      startPolling(jobId, callbacks?.onCompleted, callbacks?.onFailed)
    }
  }

  onUnmounted(stop)

  return {
    status,
    progress,
    message,
    tripId,
    error,
    streaming,
    usingPolling,
    start,
    stop,
  }
}
