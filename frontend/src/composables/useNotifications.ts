import { tripsApi } from '@/api/trips'
import { useSettingsStore } from '@/stores/settings'
import { isAndroid, isTauri } from '@/utils/platform'

const NOTIFIED_JOBS_KEY = 'tm_notified_job_ids'
const NOTIFIED_RECAP_KEY = 'tm_notified_recap_ids'
const CHANNEL_ID = 'tripmaker-updates'

let channelReady = false

function readStringSet(key: string): string[] | null {
  try {
    const raw = localStorage.getItem(key)
    if (raw === null) return null
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.map(String) : []
  } catch {
    return null
  }
}

function writeStringSet(key: string, values: string[], maxItems = 100): void {
  try {
    const trimmed = values.slice(-maxItems)
    localStorage.setItem(key, JSON.stringify(trimmed))
  } catch {
    // ignore storage quota errors
  }
}

function hashToNotificationId(input: string): number {
  let hash = 0
  for (let i = 0; i < input.length; i++) {
    hash = ((hash << 5) - hash + input.charCodeAt(i)) | 0
  }
  return Math.abs(hash) % 90000 + 1000
}

async function ensureAndroidChannel(): Promise<void> {
  if (channelReady || !isTauri() || !isAndroid()) return
  try {
    const notif = await import('@tauri-apps/plugin-notification')
    await notif.createChannel({
      id: CHANNEL_ID,
      name: 'TripMaker',
      description: 'Alertes de génération de voyages et souvenirs disponibles',
      importance: notif.Importance.High,
      visibility: notif.Visibility.Public,
      vibration: true,
    })
    channelReady = true
  } catch {
    // ignore if channel creation isn't supported
  }
}

export async function ensureNotificationPermission(): Promise<boolean> {
  if (typeof window === 'undefined') return false

  if (isTauri()) {
    try {
      const notif = await import('@tauri-apps/plugin-notification')
      let granted = await notif.isPermissionGranted()
      if (!granted) {
        const res = await notif.requestPermission()
        granted = res === 'granted'
      }
      if (granted) {
        await ensureAndroidChannel()
      }
      return granted
    } catch {
      return false
    }
  }

  if (!('Notification' in window)) return false
  if (Notification.permission === 'granted') return true
  if (Notification.permission === 'denied') return false
  try {
    const res = await Notification.requestPermission()
    return res === 'granted'
  } catch {
    return false
  }
}

export async function sendPhoneNotification(opts: {
  id?: number
  title: string
  body: string
  scheduleAt?: Date
}): Promise<void> {
  const settings = useSettingsStore()
  if (!settings.notificationsEnabled) return

  const granted = await ensureNotificationPermission()
  if (!granted) return

  if (isTauri()) {
    try {
      const notif = await import('@tauri-apps/plugin-notification')
      const payload: Parameters<typeof notif.sendNotification>[0] = {
        id: opts.id ?? Math.floor(Date.now() % 100000),
        title: opts.title,
        body: opts.body,
        autoCancel: true,
      }
      if (isAndroid()) {
        payload.channelId = CHANNEL_ID
      }
      if (opts.scheduleAt && opts.scheduleAt.getTime() > Date.now() + 5000) {
        payload.schedule = notif.Schedule.at(opts.scheduleAt, false, true)
      }
      notif.sendNotification(payload)
    } catch {
      // ignore notification delivery errors
    }
    return
  }

  // Web fallback: immediate notifications only
  if (!opts.scheduleAt && typeof window !== 'undefined' && 'Notification' in window) {
    try {
      new Notification(opts.title, { body: opts.body })
    } catch {
      // ignore
    }
  }
}

export async function notifyTripGenerated(jobId: string, label?: string): Promise<void> {
  if (!jobId) return
  const seen = readStringSet(NOTIFIED_JOBS_KEY) ?? []
  if (seen.includes(jobId)) return
  seen.push(jobId)
  writeStringSet(NOTIFIED_JOBS_KEY, seen, 50)

  const suffix = label ? ` (${label})` : ''
  await sendPhoneNotification({
    id: hashToNotificationId(`job:${jobId}`),
    title: 'Voyage prêt',
    body: `Votre itinéraire${suffix} est prêt.`,
  })
}

export async function scheduleTripHistoryNotification(
  tripId: number,
  tripTitle: string,
  completedAt: Date = new Date(),
): Promise<void> {
  if (!isTauri() || !isAndroid()) return
  const settings = useSettingsStore()
  if (!settings.notificationsEnabled) return

  const targetDate = new Date(completedAt.getTime() + 30 * 24 * 60 * 60 * 1000)
  await sendPhoneNotification({
    id: 100000 + tripId,
    title: 'Souvenir disponible',
    body: `Votre voyage « ${tripTitle} » est maintenant disponible dans l’historique.`,
    scheduleAt: targetDate,
  })
}

export async function checkNewHistoryTrips(): Promise<void> {
  const settings = useSettingsStore()
  if (!settings.notificationsEnabled) return

  try {
    const recap = await tripsApi.pastRecap()
    const currentIds = recap.trips.map((t) => String(t.id))
    const stored = readStringSet(NOTIFIED_RECAP_KEY)

    // First run: record existing history trips silently to avoid spamming old souvenirs
    if (stored === null) {
      writeStringSet(NOTIFIED_RECAP_KEY, currentIds, 200)
      return
    }

    const seenSet = new Set(stored)
    const newlyAvailable = recap.trips.filter((t) => !seenSet.has(String(t.id)))
    if (newlyAvailable.length === 0) return

    for (const trip of newlyAvailable) {
      seenSet.add(String(trip.id))
      await sendPhoneNotification({
        id: 100000 + trip.id,
        title: 'Souvenir disponible',
        body: `Votre voyage « ${trip.title} » est maintenant disponible dans l’historique.`,
      })
    }
    writeStringSet(NOTIFIED_RECAP_KEY, Array.from(seenSet), 200)
  } catch {
    // ignore offline or transient errors
  }
}
