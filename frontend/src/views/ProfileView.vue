<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  CheckCircle2,
  ChevronRight,
  HardDrive,
  History,
  LogOut,
  Minus,
  Plus,
  RefreshCw,
  Server,
  Trash2,
  Volume2,
  XCircle,
} from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import ServerConfigModal from '@/components/common/ServerConfigModal.vue'
import { useOfflineSync } from '@/composables/useOfflineSync'
import { profileSchema } from '@/schemas/auth'
import { useAuthStore } from '@/stores/auth'
import { useOfflineStore } from '@/stores/offline'
import { useSettingsStore } from '@/stores/settings'
import { extractApiError } from '@/utils/errors'
import { formatDateTime, formatDistance, formatTransportMode } from '@/utils/format'

const router = useRouter()
const auth = useAuthStore()
const settings = useSettingsStore()
const offlineStore = useOfflineStore()
const { listOfflineTrips, removeOfflineTrip, syncOffline } = useOfflineSync()

const name = ref(auth.user?.name ?? '')
const defaultCarCapacity = ref(auth.user?.default_car_capacity ?? 5)
const savingProfile = ref(false)
const profileError = ref<string | null>(null)

const showServerModal = ref(false)
const testingServer = ref(false)
const serverTest = ref<'ok' | 'fail' | null>(null)

function stepCapacity(delta: number): void {
  defaultCarCapacity.value = Math.max(1, Math.min(9, defaultCarCapacity.value + delta))
}

async function saveProfile(): Promise<void> {
  profileError.value = null
  const parsed = profileSchema.safeParse({
    name: name.value,
    default_car_capacity: defaultCarCapacity.value,
  })
  if (!parsed.success) {
    profileError.value = parsed.error.issues[0]?.message ?? 'Valeurs invalides.'
    return
  }

  savingProfile.value = true
  try {
    await auth.updateProfile(parsed.data)
    settings.notify('Profil mis à jour.', 'success')
  } catch (err) {
    profileError.value = extractApiError(err, 'Enregistrement impossible.').message
  } finally {
    savingProfile.value = false
  }
}

async function testConnection(): Promise<void> {
  testingServer.value = true
  serverTest.value = null
  try {
    const ok = await settings.testServer()
    serverTest.value = ok ? 'ok' : 'fail'
  } finally {
    testingServer.value = false
  }
}

async function handleSyncOffline(): Promise<void> {
  try {
    await syncOffline()
    settings.notify('Stockage hors-ligne synchronisé.', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Synchronisation impossible.').message, 'warning')
  }
}

async function handleRemoveOffline(id: number): Promise<void> {
  await removeOfflineTrip(id)
  settings.notify('Voyage retiré du stockage local.', 'info')
}

async function handleLogout(): Promise<void> {
  await auth.logout()
  void router.replace('/login')
}

onMounted(() => {
  void listOfflineTrips()
})
</script>

<template>
  <div class="profile-page">
    <!-- User profile -->
    <section class="card panel">
      <div class="panel-head">
        <h2>Mon compte</h2>
        <span class="muted">{{ auth.user?.email }}</span>
      </div>

      <form class="form" novalidate @submit.prevent="saveProfile">
        <div class="field">
          <label class="field-label" for="prof-name">Nom affiché</label>
          <input id="prof-name" v-model="name" type="text" class="input" maxlength="100" />
        </div>

        <div class="capacity-row">
          <div>
            <div class="row-title">Capacité voiture par défaut</div>
            <div class="row-sub">Appliquée aux nouveaux roadtrips en voiture</div>
          </div>
          <div class="stepper">
            <button
              type="button"
              class="stepper-btn"
              aria-label="Diminuer"
              :disabled="defaultCarCapacity <= 1"
              @click="stepCapacity(-1)"
            >
              <Minus :size="15" :stroke-width="1.5" />
            </button>
            <span class="stepper-val tabular">{{ defaultCarCapacity }}</span>
            <button
              type="button"
              class="stepper-btn"
              aria-label="Augmenter"
              :disabled="defaultCarCapacity >= 9"
              @click="stepCapacity(1)"
            >
              <Plus :size="15" :stroke-width="1.5" />
            </button>
          </div>
        </div>

        <span v-if="profileError" class="field-error">{{ profileError }}</span>

        <AppButton type="submit" variant="primary" :loading="savingProfile">
          Enregistrer le profil
        </AppButton>
      </form>
    </section>

    <!-- Voice & guidance -->
    <section class="card panel">
      <h2>Guidage</h2>
      <div class="setting-row">
        <div class="setting-left">
          <Volume2 :size="18" :stroke-width="1.5" class="setting-icon" />
          <div>
            <div class="row-title">Annonces vocales</div>
            <div class="row-sub">Instructions en français pendant la navigation</div>
          </div>
        </div>
        <button
          type="button"
          class="switch"
          :class="{ on: settings.voiceEnabled }"
          role="switch"
          :aria-checked="settings.voiceEnabled"
          @click="settings.setVoiceEnabled(!settings.voiceEnabled)"
        >
          <span class="switch-thumb" />
        </button>
      </div>
    </section>

    <!-- Server configuration -->
    <section class="card panel">
      <div class="panel-head">
        <h2>Serveur API</h2>
        <span v-if="serverTest === 'ok'" class="status-ok">
          <CheckCircle2 :size="15" :stroke-width="1.5" />
          En ligne
        </span>
        <span v-else-if="serverTest === 'fail'" class="status-fail">
          <XCircle :size="15" :stroke-width="1.5" />
          Injoignable
        </span>
      </div>
      <div class="setting-row">
        <div class="setting-left">
          <Server :size="18" :stroke-width="1.5" class="setting-icon" />
          <div class="min-0">
            <div class="row-title tabular">
              {{ settings.activeServerUrl || 'Origine courante (/api/v1)' }}
            </div>
            <div class="row-sub">Adresse de synchronisation des voyages</div>
          </div>
        </div>
      </div>
      <div class="btn-row">
        <AppButton variant="secondary" size="sm" :loading="testingServer" @click="testConnection">
          Tester
        </AppButton>
        <AppButton variant="secondary" size="sm" @click="showServerModal = true">
          Configurer l’URL
        </AppButton>
      </div>
    </section>

    <!-- Offline trips manager -->
    <section class="card panel">
      <div class="panel-head">
        <div class="setting-left">
          <HardDrive :size="18" :stroke-width="1.5" class="setting-icon" />
          <h2>Voyages hors-ligne</h2>
        </div>
        <AppButton
          variant="secondary"
          size="sm"
          :loading="offlineStore.syncing"
          @click="handleSyncOffline"
        >
          <RefreshCw :size="14" :stroke-width="1.5" />
          Synchroniser
        </AppButton>
      </div>
      <p v-if="offlineStore.lastSyncAt" class="row-sub tabular">
        Dernière synchronisation : {{ formatDateTime(offlineStore.lastSyncAt) }}
      </p>

      <p v-if="offlineStore.cachedTrips.length === 0" class="muted-note">
        Aucun voyage enregistré localement.
      </p>
      <ul v-else class="offline-list">
        <li v-for="item in offlineStore.cachedTrips" :key="item.id" class="offline-row">
          <RouterLink :to="`/trips/${item.id}`" class="offline-link">
            <span class="row-title">{{ item.title }}</span>
            <span class="row-sub tabular">
              {{ formatTransportMode(item.transport_mode) }}
              · {{ formatDistance(item.total_distance_meters) }}
              <template v-if="item.has_tiles"> · Carte incluse</template>
            </span>
          </RouterLink>
          <button
            type="button"
            class="del-btn"
            aria-label="Supprimer la copie hors-ligne"
            @click="handleRemoveOffline(item.id)"
          >
            <Trash2 :size="15" :stroke-width="1.5" />
          </button>
        </li>
      </ul>
    </section>

    <!-- Links -->
    <RouterLink to="/recap" class="card link-row">
      <span class="setting-left">
        <History :size="18" :stroke-width="1.5" class="setting-icon" />
        <span>
          <span class="row-title block">Souvenirs passés</span>
          <span class="row-sub">Voyages terminés il y a plus d’un mois</span>
        </span>
      </span>
      <ChevronRight :size="17" :stroke-width="1.5" class="muted" />
    </RouterLink>

    <AppButton variant="danger" block @click="handleLogout">
      <LogOut :size="16" :stroke-width="1.5" />
      Se déconnecter
    </AppButton>

    <ServerConfigModal :open="showServerModal" @close="showServerModal = false" />
  </div>
</template>

<style scoped>
.profile-page {
  max-width: 720px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.panel {
  padding: 18px 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.capacity-row,
.setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.setting-left {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.min-0 {
  min-width: 0;
}

.setting-icon {
  color: var(--text-muted);
  flex-shrink: 0;
}

.row-title {
  font-size: 14px;
  font-weight: 500;
  color: var(--text);
}

.row-title.block {
  display: block;
}

.row-sub {
  font-size: 12px;
  color: var(--text-muted);
}

.muted-note {
  font-size: 13px;
  color: var(--text-muted);
}

.stepper {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.stepper-btn {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border-strong);
  background: var(--surface-raised);
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.stepper-val {
  min-width: 24px;
  text-align: center;
  font-size: 15px;
  font-weight: 600;
}

.switch {
  position: relative;
  width: 44px;
  height: 26px;
  border-radius: 999px;
  border: 1px solid var(--border-strong);
  background: var(--surface-raised);
  padding: 2px;
  transition: background-color var(--t-fast) var(--ease);
  flex-shrink: 0;
}

.switch.on {
  background: var(--accent);
  border-color: var(--accent);
}

.switch-thumb {
  display: block;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--surface);
  transition: transform var(--t-fast) var(--ease);
}

.switch.on .switch-thumb {
  transform: translateX(18px);
}

.btn-row {
  display: flex;
  gap: 8px;
}

.status-ok,
.status-fail {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 13px;
  font-weight: 500;
}

.status-ok {
  color: var(--success);
}

.status-fail {
  color: var(--danger);
}

.offline-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.offline-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.offline-link {
  display: flex;
  flex-direction: column;
  gap: 1px;
  text-decoration: none;
  min-width: 0;
  flex: 1;
}

.del-btn {
  width: 34px;
  height: 34px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .del-btn:hover {
    color: var(--danger);
    background: var(--danger-soft);
  }
}

.link-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px;
  text-decoration: none;
  color: inherit;
}

@media (hover: hover) and (pointer: fine) {
  .link-row:hover {
    border-color: var(--border-strong);
    text-decoration: none;
  }
}
</style>
