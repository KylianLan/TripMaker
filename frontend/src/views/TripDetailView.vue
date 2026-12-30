<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Check,
  CheckCircle2,
  Clock,
  ExternalLink,
  Navigation,
  Pencil,
  Plus,
  Route,
  Share2,
  Trash2,
  Users,
  WifiOff,
  X,
} from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import AppModal from '@/components/common/AppModal.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import VehicleSelector from '@/components/common/VehicleSelector.vue'
import TripMap from '@/components/map/TripMap.vue'
import StopRoadbook from '@/components/trip/StopRoadbook.vue'
import AvoidZoneEditor from '@/components/trip/AvoidZoneEditor.vue'
import ExternalGpsSheet from '@/components/export/ExternalGpsSheet.vue'
import ShareTripModal from '@/components/friends/ShareTripModal.vue'
import OfflineBadge from '@/components/offline/OfflineBadge.vue'
import { useOfflineSync } from '@/composables/useOfflineSync'
import { useAuthStore } from '@/stores/auth'
import { useSettingsStore } from '@/stores/settings'
import { useTripsStore } from '@/stores/trips'
import type { AvoidZone, AvoidZoneInput, TransportMode, TripStop } from '@/types'
import { extractApiError } from '@/utils/errors'
import {
  AVOID_REASON_COLORS,
  AVOID_REASON_LABELS,
  formatDistance,
  formatDuration,
  formatMaxPassengers,
  formatMemberRole,
  formatTransportMode,
  formatTripTheme,
} from '@/utils/format'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const tripsStore = useTripsStore()
const settings = useSettingsStore()
const { getOfflineTrip, readTilesBuffer } = useOfflineSync()

const mapRef = ref<InstanceType<typeof TripMap> | null>(null)
const offlineTilesBuffer = ref<ArrayBuffer | null>(null)
const loadedOffline = ref(false)

const showGpsSheet = ref(false)
const showShareModal = ref(false)
const showEditModal = ref(false)
const showZoneModal = ref(false)
const showDeleteConfirm = ref(false)

import { nextTick } from 'vue'

const editTitle = ref('')
const editMode = ref<TransportMode>('car')
const editCapacity = ref(5)
const editAvoidHighways = ref(false)
const editAvoidTolls = ref(false)
const savingEdit = ref(false)

const isRenaming = ref(false)
const renameValue = ref('')
const renameInputRef = ref<HTMLInputElement | null>(null)
const savingRename = ref(false)

const editingZone = ref<AvoidZone | null>(null)
const savingZone = ref(false)

const busyStopId = ref<number | null>(null)
const reordering = ref(false)
const completing = ref(false)
const deleting = ref(false)

const tripId = computed(() => Number(route.params.id))
const trip = computed(() => tripsStore.currentTrip)

const isCreator = computed(() => {
  if (!trip.value || !auth.user) return false
  return (
    trip.value.is_owner === true ||
    trip.value.my_role === 'owner' ||
    trip.value.creator?.id === auth.user.id ||
    trip.value.user_role === 'creator' ||
    trip.value.creator_id === auth.user.id
  )
})

const canEditZones = computed(() => {
  if (!trip.value) return false
  return (
    isCreator.value ||
    trip.value.my_role === 'traveler' ||
    trip.value.user_role === 'traveler'
  )
})

const startLabel = computed(() => trip.value?.start?.label || trip.value?.start_label || '')
const endLabel = computed(() => trip.value?.end?.label || trip.value?.end_label || '')

const sortedStops = computed(() =>
  [...(trip.value?.stops ?? [])].sort((a, b) => a.position - b.position),
)

const activeMembers = computed(() =>
  (trip.value?.members ?? []).filter((m) => m.status === 'accepted' || m.status === 'pending'),
)

async function loadTrip(): Promise<void> {
  if (!tripId.value) return
  loadedOffline.value = false
  offlineTilesBuffer.value = null
  try {
    await tripsStore.fetchTrip(tripId.value)
  } catch {
    const cached = await getOfflineTrip(tripId.value)
    if (cached?.trip) {
      tripsStore.currentTrip = cached.trip
      loadedOffline.value = true
      if (cached.tilesPath) {
        offlineTilesBuffer.value = await readTilesBuffer(cached.tilesPath)
      }
    } else {
      settings.notify('Voyage introuvable ou serveur inaccessible.', 'danger')
    }
  }
}

function openEdit(): void {
  if (!trip.value) return
  editTitle.value = trip.value.title
  editMode.value = trip.value.transport_mode
  editCapacity.value = trip.value.max_passengers ?? auth.user?.default_car_capacity ?? 5
  editAvoidHighways.value = Boolean(trip.value.avoid_highways)
  editAvoidTolls.value = Boolean(trip.value.avoid_tolls)
  showEditModal.value = true
}

async function saveEdit(): Promise<void> {
  if (!trip.value) return
  const cleanedTitle = editTitle.value.trim()
  if (!cleanedTitle) {
    settings.notify('Le titre du voyage ne peut pas être vide.', 'warning')
    return
  }
  savingEdit.value = true
  try {
    await tripsStore.updateTrip(trip.value.id, {
      title: cleanedTitle,
      transport_mode: editMode.value,
      car_capacity: editMode.value === 'car' ? editCapacity.value : null,
      avoid_highways: editMode.value !== 'bike' ? editAvoidHighways.value : false,
      avoid_tolls: editMode.value !== 'bike' ? editAvoidTolls.value : false,
    })
    showEditModal.value = false
    settings.notify('Voyage mis à jour.', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Modification impossible.').message, 'danger')
  } finally {
    savingEdit.value = false
  }
}

async function startRename(): Promise<void> {
  if (!trip.value) return
  renameValue.value = trip.value.title
  isRenaming.value = true
  await nextTick()
  renameInputRef.value?.focus()
  renameInputRef.value?.select()
}

function cancelRename(): void {
  isRenaming.value = false
  renameValue.value = ''
}

async function saveRename(): Promise<void> {
  if (!trip.value || savingRename.value) return
  const cleaned = renameValue.value.trim()
  if (!cleaned) {
    settings.notify('Le titre du voyage ne peut pas être vide.', 'warning')
    return
  }
  if (cleaned === trip.value.title) {
    isRenaming.value = false
    return
  }
  savingRename.value = true
  try {
    await tripsStore.updateTrip(trip.value.id, { title: cleaned })
    isRenaming.value = false
    settings.notify('Nom du voyage mis à jour.', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Modification du nom impossible.').message, 'danger')
  } finally {
    savingRename.value = false
  }
}

async function moveStop(index: number, delta: number): Promise<void> {
  if (!trip.value) return
  const list = [...sortedStops.value]
  const target = index + delta
  if (target < 0 || target >= list.length) return
  const [moved] = list.splice(index, 1)
  list.splice(target, 0, moved)

  reordering.value = true
  try {
    await tripsStore.reorderStops(
      trip.value.id,
      list.map((s) => s.id),
    )
    settings.notify('Ordre des étapes recalculé.', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Réorganisation impossible.').message, 'danger')
  } finally {
    reordering.value = false
  }
}

async function regenerateStop(stop: TripStop): Promise<void> {
  if (!trip.value) return
  busyStopId.value = stop.id
  try {
    await tripsStore.regenerateStop(trip.value.id, stop.id)
    settings.notify('Étape remplacée.', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Remplacement impossible.').message, 'danger')
  } finally {
    busyStopId.value = null
  }
}

async function removeStop(stop: TripStop): Promise<void> {
  if (!trip.value) return
  busyStopId.value = stop.id
  try {
    await tripsStore.deleteStop(trip.value.id, stop.id)
    settings.notify('Étape supprimée et itinéraire recalculé.', 'info')
  } catch (err) {
    settings.notify(extractApiError(err, 'Suppression impossible.').message, 'danger')
  } finally {
    busyStopId.value = null
  }
}

function focusStop(stop: TripStop): void {
  mapRef.value?.flyTo(stop.longitude, stop.latitude, 13.5)
}

function openNewZone(): void {
  editingZone.value = null
  showZoneModal.value = true
}

function openEditZone(zone: AvoidZone): void {
  editingZone.value = zone
  showZoneModal.value = true
}

async function saveZone(payload: AvoidZoneInput): Promise<void> {
  if (!trip.value) return
  savingZone.value = true
  try {
    if (editingZone.value) {
      await tripsStore.updateAvoidZone(trip.value.id, editingZone.value.id, payload)
      settings.notify('Zone modifiée et trajet recalculé.', 'success')
    } else {
      await tripsStore.addAvoidZone(trip.value.id, payload)
      settings.notify('Zone ajoutée et trajet recalculé.', 'success')
    }
    showZoneModal.value = false
    editingZone.value = null
  } catch (err) {
    settings.notify(extractApiError(err, 'Enregistrement de la zone impossible.').message, 'danger')
  } finally {
    savingZone.value = false
  }
}

async function deleteZone(zoneId: number): Promise<void> {
  if (!trip.value) return
  try {
    await tripsStore.deleteAvoidZone(trip.value.id, zoneId)
    settings.notify('Zone retirée.', 'info')
  } catch (err) {
    settings.notify(extractApiError(err, 'Suppression de la zone impossible.').message, 'danger')
  }
}

async function handleComplete(): Promise<void> {
  if (!trip.value) return
  completing.value = true
  try {
    await tripsStore.completeTrip(trip.value.id)
    settings.notify('Voyage marqué comme terminé. Il réapparaîtra dans vos souvenirs dans 1 mois.', 'success', 5000)
    void router.replace('/')
  } catch (err) {
    settings.notify(extractApiError(err, 'Action impossible.').message, 'danger')
  } finally {
    completing.value = false
  }
}

async function handleDeleteOrLeave(): Promise<void> {
  if (!trip.value) return
  deleting.value = true
  try {
    await tripsStore.removeTrip(trip.value.id)
    showDeleteConfirm.value = false
    settings.notify(isCreator.value ? 'Voyage supprimé.' : 'Voyage retiré de votre liste.', 'info')
    void router.replace('/')
  } catch (err) {
    settings.notify(extractApiError(err, 'Action impossible.').message, 'danger')
  } finally {
    deleting.value = false
  }
}

onMounted(() => {
  void loadTrip()
})
</script>

<template>
  <div class="detail-page">
    <LoadingSpinner v-if="tripsStore.detailLoading && !trip" />

    <template v-else-if="trip">
      <div v-if="loadedOffline" class="banner banner-warning">
        <WifiOff :size="16" :stroke-width="1.5" />
        <span>Affichage depuis la copie hors-ligne enregistrée sur cet appareil.</span>
      </div>

      <div class="detail-layout">
        <!-- Map & header column -->
        <div class="detail-main">
          <TripMap
            ref="mapRef"
            height="320px"
            :route-geo-json="trip.route_geojson"
            :stops="sortedStops"
            :avoid-zones="trip.avoid_zones"
            :offline-tiles-buffer="offlineTilesBuffer"
            :offline-source-key="`trip-${trip.id}`"
            @stop-click="focusStop"
          />

          <section class="card summary-card">
            <div class="title-row">
              <div class="title-block">
                <form v-if="isRenaming" class="inline-rename-form" @submit.prevent="saveRename">
                  <input
                    ref="renameInputRef"
                    v-model="renameValue"
                    type="text"
                    class="input inline-rename-input"
                    maxlength="180"
                    aria-label="Nouveau nom du voyage"
                    @keydown.esc.prevent="cancelRename"
                  />
                  <button
                    type="submit"
                    class="mini-btn mini-confirm"
                    aria-label="Enregistrer le nom"
                    :disabled="savingRename"
                  >
                    <Check :size="15" :stroke-width="1.5" />
                  </button>
                  <button
                    type="button"
                    class="mini-btn"
                    aria-label="Annuler"
                    :disabled="savingRename"
                    @click="cancelRename"
                  >
                    <X :size="15" :stroke-width="1.5" />
                  </button>
                </form>
                <div v-else class="heading-wrap">
                  <h2 class="trip-heading">{{ trip.title }}</h2>
                  <button
                    v-if="isCreator && !loadedOffline"
                    type="button"
                    class="mini-btn rename-trigger"
                    aria-label="Renommer le voyage"
                    title="Renommer le voyage"
                    @click="startRename"
                  >
                    <Pencil :size="14" :stroke-width="1.5" />
                  </button>
                </div>
                <p class="route-sub">
                  {{ startLabel }}
                  <template v-if="endLabel && endLabel !== startLabel">
                    → {{ endLabel }}
                  </template>
                  <template v-else> · Boucle</template>
                </p>
              </div>
              <OfflineBadge :trip-id="trip.id" />
            </div>

            <p v-if="trip.summary" class="trip-summary">{{ trip.summary }}</p>

            <div
              v-if="(trip.themes && trip.themes.length > 0) || trip.avoid_highways || trip.avoid_tolls"
              class="themes-row"
            >
              <span v-for="theme in (trip.themes ?? [])" :key="theme" class="chip chip-accent">
                {{ formatTripTheme(theme) }}
              </span>
              <span v-if="trip.avoid_highways" class="chip">Sans autoroutes</span>
              <span v-if="trip.avoid_tolls" class="chip">Sans péages</span>
            </div>

            <div class="stats-strip">
              <div class="stat-pill tabular">
                <Route :size="15" :stroke-width="1.5" />
                {{ formatDistance(trip.total_distance_meters) }}
              </div>
              <div class="stat-pill tabular">
                <Clock :size="15" :stroke-width="1.5" />
                {{ formatDuration(trip.total_duration_seconds) }}
              </div>
              <div class="stat-pill tabular">
                <Users :size="15" :stroke-width="1.5" />
                {{ formatTransportMode(trip.transport_mode) }} ·
                {{ formatMaxPassengers(trip.transport_mode, trip.max_passengers) }}
              </div>
            </div>

            <div class="primary-actions">
              <RouterLink :to="`/trips/${trip.id}/navigate`" class="btn-link">
                <AppButton variant="primary" block>
                  <Navigation :size="16" :stroke-width="1.5" />
                  Démarrer le guidage
                </AppButton>
              </RouterLink>
              <AppButton variant="secondary" block @click="showGpsSheet = true">
                <ExternalLink :size="16" :stroke-width="1.5" />
                Export GPS
              </AppButton>
            </div>

            <div class="secondary-actions">
              <AppButton
                v-if="isCreator && !loadedOffline"
                variant="secondary"
                size="sm"
                @click="showShareModal = true"
              >
                <Share2 :size="14" :stroke-width="1.5" />
                Partager / Inviter
              </AppButton>
              <AppButton
                v-if="isCreator && !loadedOffline"
                variant="secondary"
                size="sm"
                @click="openEdit"
              >
                <Pencil :size="14" :stroke-width="1.5" />
                Modifier
              </AppButton>
              <AppButton
                v-if="isCreator && trip.status !== 'completed' && !loadedOffline"
                variant="secondary"
                size="sm"
                :loading="completing"
                @click="handleComplete"
              >
                <CheckCircle2 :size="14" :stroke-width="1.5" />
                Terminer
              </AppButton>
              <AppButton
                v-if="!loadedOffline"
                variant="danger"
                size="sm"
                @click="showDeleteConfirm = true"
              >
                <Trash2 :size="14" :stroke-width="1.5" />
                {{ isCreator ? 'Supprimer' : 'Quitter' }}
              </AppButton>
            </div>
          </section>

          <!-- Avoid zones -->
          <section class="card section-card">
            <div class="section-head">
              <h3>Zones à éviter</h3>
              <AppButton
                v-if="canEditZones && !loadedOffline"
                variant="secondary"
                size="sm"
                @click="openNewZone"
              >
                <Plus :size="14" :stroke-width="1.5" />
                Ajouter
              </AppButton>
            </div>
            <p v-if="!trip.avoid_zones || trip.avoid_zones.length === 0" class="muted-note">
              Aucune zone exclue sur cet itinéraire.
            </p>
            <ul v-else class="plain-list">
              <li v-for="zone in trip.avoid_zones" :key="zone.id" class="zone-item">
                <span
                  class="zone-dot"
                  :style="{ background: AVOID_REASON_COLORS[zone.reason_category] }"
                />
                <div class="zone-body">
                  <span class="zone-name">
                    {{ zone.label || AVOID_REASON_LABELS[zone.reason_category] }}
                  </span>
                  <span class="zone-meta">
                    {{ AVOID_REASON_LABELS[zone.reason_category] }}
                    <template v-if="zone.reason_details"> · {{ zone.reason_details }}</template>
                  </span>
                </div>
                <div v-if="canEditZones && !loadedOffline" class="zone-btns">
                  <button type="button" class="mini-btn" aria-label="Modifier" @click="openEditZone(zone)">
                    <Pencil :size="14" :stroke-width="1.5" />
                  </button>
                  <button type="button" class="mini-btn mini-danger" aria-label="Supprimer" @click="deleteZone(zone.id)">
                    <Trash2 :size="14" :stroke-width="1.5" />
                  </button>
                </div>
              </li>
            </ul>
          </section>

          <!-- Members -->
          <section v-if="activeMembers.length > 0" class="card section-card">
            <h3>Participants et lecteurs</h3>
            <ul class="plain-list">
              <li v-for="m in activeMembers" :key="m.user_id" class="member-row">
                <span class="member-name">{{ m.name }}</span>
                <span class="chip">
                  {{ formatMemberRole(m.role) }}
                  <template v-if="m.status === 'pending'"> · En attente</template>
                </span>
              </li>
            </ul>
          </section>
        </div>

        <!-- Roadbook column -->
        <aside class="detail-roadbook">
          <div class="roadbook-head">
            <h3>Carnet de route</h3>
            <span class="muted tabular">{{ sortedStops.length }} étapes</span>
          </div>
          <StopRoadbook
            :stops="sortedStops"
            :editable="isCreator && !loadedOffline"
            :busy-stop-id="busyStopId"
            :reordering="reordering"
            @move-up="(i) => moveStop(i, -1)"
            @move-down="(i) => moveStop(i, 1)"
            @regenerate="regenerateStop"
            @remove="removeStop"
            @focus="focusStop"
          />
        </aside>
      </div>

      <ExternalGpsSheet :open="showGpsSheet" :trip="trip" @close="showGpsSheet = false" />

      <ShareTripModal
        :open="showShareModal"
        :trip="trip"
        @close="showShareModal = false"
        @updated="loadTrip"
      />

      <AppModal :open="showEditModal" title="Modifier le voyage" @close="showEditModal = false">
        <div class="field">
          <label class="field-label" for="edit-trip-title">Titre</label>
          <input id="edit-trip-title" v-model="editTitle" type="text" class="input" maxlength="180" />
        </div>
        <div class="field">
          <span class="field-label">Mode de transport</span>
          <VehicleSelector v-model="editMode" v-model:car-capacity="editCapacity" />
          <div v-if="editMode !== 'bike'" class="route-prefs-row">
            <button
              type="button"
              class="pref-chip"
              :class="{ active: editAvoidHighways }"
              :aria-pressed="editAvoidHighways"
              @click="editAvoidHighways = !editAvoidHighways"
            >
              Éviter les autoroutes
            </button>
            <button
              type="button"
              class="pref-chip"
              :class="{ active: editAvoidTolls }"
              :aria-pressed="editAvoidTolls"
              @click="editAvoidTolls = !editAvoidTolls"
            >
              Éviter les péages
            </button>
          </div>
          <span class="field-hint">Le tracé sera automatiquement recalculé.</span>
        </div>
        <template #footer>
          <AppButton variant="ghost" @click="showEditModal = false">Annuler</AppButton>
          <AppButton variant="primary" :loading="savingEdit" @click="saveEdit">Enregistrer</AppButton>
        </template>
      </AppModal>

      <AppModal
        :open="showZoneModal"
        :title="editingZone ? 'Modifier la zone évitée' : 'Ajouter une zone évitée'"
        width="560px"
        @close="showZoneModal = false"
      >
        <AvoidZoneEditor
          :route-geo-json="trip.route_geojson"
          :stops="sortedStops"
          :existing-zones="(trip.avoid_zones ?? []).filter((z) => z.id !== editingZone?.id)"
          :initial-zone="editingZone"
          :saving="savingZone"
          @save="saveZone"
          @cancel="showZoneModal = false"
        />
      </AppModal>

      <AppModal
        :open="showDeleteConfirm"
        :title="isCreator ? 'Supprimer ce voyage' : 'Quitter ce voyage'"
        @close="showDeleteConfirm = false"
      >
        <p class="secondary">
          <template v-if="isCreator">
            Le voyage sera définitivement annulé et retiré de la liste de tous les participants.
          </template>
          <template v-else>
            Le voyage sera retiré de votre liste personnelle sans affecter le créateur ni les autres participants.
          </template>
        </p>
        <template #footer>
          <AppButton variant="ghost" @click="showDeleteConfirm = false">Annuler</AppButton>
          <AppButton variant="danger" :loading="deleting" @click="handleDeleteOrLeave">
            {{ isCreator ? 'Supprimer' : 'Quitter' }}
          </AppButton>
        </template>
      </AppModal>
    </template>
  </div>
</template>

<style scoped>
.detail-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.detail-layout {
  display: grid;
  grid-template-columns: 1fr;
  gap: 20px;
}

@media (min-width: 1024px) {
  .detail-layout {
    grid-template-columns: 1.15fr 0.85fr;
    align-items: start;
  }
}

.detail-main {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.summary-card,
.section-card {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.title-block {
  flex: 1;
  min-width: 0;
}

.heading-wrap {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.rename-trigger {
  flex-shrink: 0;
  margin-top: 1px;
}

.inline-rename-form {
  display: flex;
  align-items: center;
  gap: 6px;
}

.inline-rename-input {
  flex: 1;
  min-width: 0;
  min-height: 36px;
  font-size: 16px;
  font-weight: 600;
}

.mini-confirm {
  color: var(--accent);
  border-color: var(--accent);
  background: var(--accent-soft);
}

.trip-heading {
  font-size: 20px;
  font-weight: 600;
}

.route-prefs-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}

.pref-chip {
  min-height: 36px;
  padding: 0 12px;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  transition:
    color var(--t-fast) var(--ease),
    background-color var(--t-fast) var(--ease),
    border-color var(--t-fast) var(--ease),
    transform var(--t-fast) var(--ease);
}

.pref-chip:active {
  transform: scale(0.97);
}

@media (hover: hover) and (pointer: fine) {
  .pref-chip:hover {
    border-color: var(--border-strong);
    color: var(--text);
  }
}

.pref-chip.active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent);
}

.route-sub {
  font-size: 13px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.trip-summary {
  font-size: 14px;
  color: var(--text-secondary);
  line-height: 1.5;
}

.themes-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.stats-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.stat-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: var(--radius-chip);
  background: var(--surface-raised);
  border: 1px solid var(--border);
  font-size: 13px;
  font-weight: 500;
  color: var(--text);
}

.primary-actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.btn-link {
  text-decoration: none;
}

.secondary-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.muted-note {
  font-size: 13px;
  color: var(--text-muted);
}

.plain-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.zone-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.zone-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}

.zone-body {
  display: flex;
  flex-direction: column;
  gap: 1px;
  flex: 1;
  min-width: 0;
}

.zone-name {
  font-size: 13px;
  font-weight: 500;
}

.zone-meta {
  font-size: 12px;
  color: var(--text-muted);
}

.zone-btns {
  display: inline-flex;
  gap: 4px;
}

.mini-btn {
  width: 32px;
  height: 32px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .mini-danger:hover {
    color: var(--danger);
    background: var(--danger-soft);
  }
}

.member-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  font-size: 14px;
}

.member-name {
  font-weight: 500;
}

.detail-roadbook {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.roadbook-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding-left: 48px;
}
</style>
