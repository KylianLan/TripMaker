import { defineStore } from 'pinia'
import { ref } from 'vue'
import { tripsApi } from '@/api/trips'
import { invitationsApi } from '@/api/invitations'
import { avoidZonesApi } from '@/api/avoidZones'
import { scheduleTripHistoryNotification } from '@/composables/useNotifications'
import type {
  AvoidZoneInput,
  GenerateTripPayload,
  GenerationJob,
  GenerationJobItem,
  PastRecapResponse,
  PendingTripInvitation,
  TransportMode,
  TripDetail,
  TripSummary,
} from '@/types'
import { extractApiError } from '@/utils/errors'

export const useTripsStore = defineStore('trips', () => {
  const trips = ref<TripSummary[]>([])
  const generationJobs = ref<GenerationJobItem[]>([])
  const draftGenerate = ref<{ payload: Partial<GenerateTripPayload>; replaceFailedJobId?: string } | null>(null)
  const pendingInvitations = ref<PendingTripInvitation[]>([])
  const currentTrip = ref<TripDetail | null>(null)
  const pastRecap = ref<PastRecapResponse | null>(null)
  const loading = ref(false)
  const detailLoading = ref(false)
  const isOfflineMode = ref(false)
  const error = ref<string | null>(null)

  async function fetchTrips(): Promise<TripSummary[]> {
    loading.value = true
    error.value = null
    try {
      const [list, invites, jobs] = await Promise.all([
        tripsApi.list(),
        invitationsApi.listPending(),
        tripsApi.listGenerationJobs().catch(() => generationJobs.value),
      ])
      trips.value = list
      pendingInvitations.value = invites
      generationJobs.value = jobs
      isOfflineMode.value = false
      return list
    } catch (err) {
      const info = extractApiError(err)
      if (info.isNetwork) {
        isOfflineMode.value = true
      } else {
        error.value = info.message
      }
      throw err
    } finally {
      loading.value = false
    }
  }

  async function fetchGenerationJobs(): Promise<GenerationJobItem[]> {
    const jobs = await tripsApi.listGenerationJobs()
    generationJobs.value = jobs
    return jobs
  }

  async function retryGenerationJob(jobId: string): Promise<GenerationJob> {
    const job = await tripsApi.retryGenerationJob(jobId)
    await fetchGenerationJobs().catch(() => undefined)
    return job
  }

  async function dismissGenerationJob(jobId: string): Promise<void> {
    await tripsApi.deleteGenerationJob(jobId)
    generationJobs.value = generationJobs.value.filter((j) => j.job_id !== jobId)
  }

  function prepareEditFailedJob(job: GenerationJobItem): void {
    draftGenerate.value = {
      payload: job.request_payload ?? {},
      replaceFailedJobId: job.job_id,
    }
  }

  function clearDraftGenerate(): void {
    draftGenerate.value = null
  }

  async function fetchTrip(id: number): Promise<TripDetail> {
    detailLoading.value = true
    error.value = null
    try {
      const detail = await tripsApi.get(id)
      currentTrip.value = detail
      isOfflineMode.value = false
      return detail
    } catch (err) {
      const info = extractApiError(err)
      if (info.isNetwork) isOfflineMode.value = true
      else error.value = info.message
      throw err
    } finally {
      detailLoading.value = false
    }
  }

  async function updateTrip(
    id: number,
    payload: {
      title?: string
      transport_mode?: TransportMode
      car_capacity?: number | null
      avoid_highways?: boolean
      avoid_tolls?: boolean
    },
  ): Promise<TripDetail> {
    const updated = await tripsApi.update(id, payload)
    currentTrip.value = updated
    trips.value = trips.value.map((t) => (t.id === id ? { ...t, ...updated } : t))
    return updated
  }

  async function completeTrip(id: number): Promise<void> {
    const title =
      currentTrip.value?.id === id
        ? currentTrip.value.title
        : trips.value.find((t) => t.id === id)?.title ?? 'Votre voyage'
    await tripsApi.complete(id)
    void scheduleTripHistoryNotification(id, title, new Date())
    trips.value = trips.value.filter((t) => t.id !== id)
    if (currentTrip.value?.id === id) {
      currentTrip.value = { ...currentTrip.value, status: 'completed', completed_at: new Date().toISOString() }
    }
  }

  async function removeTrip(id: number): Promise<void> {
    await tripsApi.remove(id)
    trips.value = trips.value.filter((t) => t.id !== id)
    if (currentTrip.value?.id === id) currentTrip.value = null
  }

  async function reorderStops(tripId: number, stopIds: number[]): Promise<TripDetail> {
    const updated = await tripsApi.reorderStops(tripId, stopIds)
    currentTrip.value = updated
    return updated
  }

  async function deleteStop(tripId: number, stopId: number): Promise<TripDetail> {
    const updated = await tripsApi.deleteStop(tripId, stopId)
    currentTrip.value = updated
    return updated
  }

  async function regenerateStop(tripId: number, stopId: number): Promise<TripDetail> {
    const updated = await tripsApi.regenerateStop(tripId, stopId)
    currentTrip.value = updated
    return updated
  }

  async function addAvoidZone(tripId: number, payload: AvoidZoneInput): Promise<TripDetail> {
    const updated = await avoidZonesApi.create(tripId, payload)
    currentTrip.value = updated
    return updated
  }

  async function updateAvoidZone(
    tripId: number,
    zoneId: number,
    payload: Partial<AvoidZoneInput>,
  ): Promise<TripDetail> {
    const updated = await avoidZonesApi.update(tripId, zoneId, payload)
    currentTrip.value = updated
    return updated
  }

  async function deleteAvoidZone(tripId: number, zoneId: number): Promise<TripDetail> {
    const updated = await avoidZonesApi.remove(tripId, zoneId)
    currentTrip.value = updated
    return updated
  }

  async function acceptInvitation(tripId: number): Promise<void> {
    await invitationsApi.accept(tripId)
    pendingInvitations.value = pendingInvitations.value.filter((i) => i.trip_id !== tripId)
    await fetchTrips()
  }

  async function declineInvitation(tripId: number): Promise<void> {
    await invitationsApi.decline(tripId)
    pendingInvitations.value = pendingInvitations.value.filter((i) => i.trip_id !== tripId)
  }

  async function fetchPastRecap(): Promise<PastRecapResponse> {
    loading.value = true
    try {
      const recap = await tripsApi.pastRecap()
      pastRecap.value = recap
      return recap
    } finally {
      loading.value = false
    }
  }

  return {
    trips,
    generationJobs,
    draftGenerate,
    pendingInvitations,
    currentTrip,
    pastRecap,
    loading,
    detailLoading,
    isOfflineMode,
    error,
    fetchTrips,
    fetchGenerationJobs,
    retryGenerationJob,
    dismissGenerationJob,
    prepareEditFailedJob,
    clearDraftGenerate,
    fetchTrip,
    updateTrip,
    completeTrip,
    removeTrip,
    reorderStops,
    deleteStop,
    regenerateStop,
    addAvoidZone,
    updateAvoidZone,
    deleteAvoidZone,
    acceptInvitation,
    declineInvitation,
    fetchPastRecap,
  }
})
